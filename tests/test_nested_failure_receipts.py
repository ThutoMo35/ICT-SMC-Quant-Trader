import json
import pytest
from ict_smc_quant import nested_stage1 as n
from test_nested_stage1 import run, rows


def check_plan(result):
    assert len(result["folds"])==2
    for f in result["folds"]:
        family=f["families"][0]
        assert [t["parameter"] for t in family["inner_trials"]]==list(n.TRIALS["logistic_regression"])
        for trial in family["inner_trials"]:
            assert len(trial["inner_folds"])==3
            for cell in trial["inner_folds"]:
                assert cell["train_n"]>=100 and cell["n"]>=30
                assert len(cell["train_sha256"])==len(cell["validation_sha256"])==64
                if cell["status"]!="scored":
                    assert cell["score"] is None and cell["prior_score"] is None
            if any(cell["status"]!="scored" for cell in trial["inner_folds"]):
                assert trial["inner_aggregate"] is None
    assert not any(result[k] for k in ("holdout_accessed","promotion_allowed","execution_authorized","final_parameters_selected"))
    json.dumps(result,allow_nan=False)


@pytest.mark.parametrize("stage",["fit","metrics"])
def test_failed_inner_cell_remains_and_only_complete_trial_selected(monkeypatch,stage):
    pytest.importorskip("sklearn")
    real=getattr(n,"_"+stage)
    calls=0
    def fail_once(*args):
        nonlocal calls
        calls+=1
        if calls==2:raise ValueError("private failure detail")
        return real(*args)
    monkeypatch.setattr(n,"_"+stage,fail_once)
    result=run(rows())
    check_plan(result)
    f=result["folds"][0]["families"][0]
    assert f["inner_trials"][0]["inner_folds"][1]["status"]==stage+"_failed"
    assert f["selected_parameter"]==1.0 and f["outer_status"]=="scored"
    assert "private failure detail" not in json.dumps(result)


def test_nonconverged_inner_never_predicts(monkeypatch):
    pytest.importorskip("sklearn")
    monkeypatch.setattr(n,"_fit",lambda *_:(None,False))
    monkeypatch.setattr(n,"_metrics",lambda *_:pytest.fail("nonconverged model must not be scored"))
    result=run(rows())
    check_plan(result)
    assert all(c["status"]=="nonconverged" for f in result["folds"] for t in f["families"][0]["inner_trials"] for c in t["inner_folds"])
    assert result["oof_predictions"]==[]
    assert not result["aggregates"]["logistic_regression"]["predictive_diagnostic_pass"]


@pytest.mark.parametrize("stage",["fit","metrics"])
@pytest.mark.parametrize("index",[0,3,6,8])
def test_resource_pressure_preserves_every_planned_cell_and_stops(monkeypatch,stage,index):
    pytest.importorskip("sklearn")
    real=getattr(n,"_"+stage)
    calls=0
    def stop(*args):
        nonlocal calls
        calls+=1
        if calls==index+1:raise MemoryError("private")
        return real(*args)
    monkeypatch.setattr(n,"_"+stage,stop)
    result=run(rows())
    check_plan(result)
    assert calls==index+1
    statuses=[]
    for f in result["folds"]:
        family=f["families"][0]
        statuses.extend(c["status"] for t in family["inner_trials"] for c in t["inner_folds"])
        statuses.append(family["outer_status"])
    assert statuses[:index]==["scored"]*index
    assert statuses[index]=="resource_deferred"
    assert all(s in ("not_attempted","resource_not_attempted") for s in statuses[index+1:])
    assert not result["aggregates"]["logistic_regression"]["predictive_diagnostic_pass"]


@pytest.mark.parametrize("stage",["fit","weights","metrics","reliability"])
def test_outer_failure_cannot_create_partial_oof(monkeypatch,stage):
    pytest.importorskip("sklearn")
    name="binary_reliability_report" if stage=="reliability" else "_"+stage
    real=getattr(n,name)
    calls=0
    def fail_once(*args):
        nonlocal calls
        calls+=1
        if calls==(7 if stage in ("fit","metrics") else 1):raise RuntimeError("private")
        return real(*args)
    monkeypatch.setattr(n,name,fail_once)
    result=run(rows())
    check_plan(result)
    f=result["folds"][0]["families"][0]
    assert f["outer_status"]=="outer_"+stage+"_failed"
    assert f["outer_score"] is None and f["outer_prior_score"] is None
    assert f["outer_probability_reliability"] is None and f["outer_prior_reliability"] is None
    assert f["outer_predictions_sha256"] is None
    assert len(result["oof_predictions"])==100
    assert not result["aggregates"]["logistic_regression"]["predictive_diagnostic_pass"]


@pytest.mark.parametrize("error",[KeyboardInterrupt,SystemExit])
def test_explicit_abort_propagates(monkeypatch,error):
    def stop(*args):raise error()
    monkeypatch.setattr(n,"_fit",stop)
    with pytest.raises(error):run(rows())


def test_choose_rejects_incomplete_inner_fold_list():
    good={"n":30,"converged":True,"score":{"log_loss":.1,"brier":.1},"prior_score":{"log_loss":.3,"brier":.3}}
    assert n.choose([{"parameter":.1,"inner_folds":[good,good]}]) is None


@pytest.mark.parametrize("allowed",[False,True])
def test_typed_resource_guard_stops_across_families_and_outer_windows(monkeypatch,allowed):
    pytest.importorskip("sklearn")
    from test_nested_stage1 import at,folds
    # For allowed=True use the incompatible fixed neural batch; otherwise the general guard.
    families=("neural_network","logistic_regression") if allowed else tuple(n.TRIALS)
    monkeypatch.setattr(n,"detect",lambda:None)
    calls=[]
    def budget(_):
        calls.append(1)
        return {"training_allowed":allowed,"batch_size":32}
    monkeypatch.setattr(n,"budget",budget)
    monkeypatch.setattr(n,"build",lambda *a,**kw:pytest.fail("resource guard must not construct model"))
    result=n.nested_development(rows(),folds=folds(),lockbox_start=at(600),families=families)
    cells=[c for f in result["folds"] for model in f["families"] for t in model["inner_trials"] for c in t["inner_folds"]]
    assert len(cells)==12*len(families)
    assert len(calls)==1
    assert [c["status"] for c in cells]==["resource_deferred"]+["not_attempted"]*(len(cells)-1)
    assert all(c["score"] is None and c["prior_score"] is None for c in cells)
    assert all(m["outer_status"]=="resource_not_attempted" for f in result["folds"] for m in f["families"])
    assert not result["oof_predictions"]
    json.dumps(result,allow_nan=False)
