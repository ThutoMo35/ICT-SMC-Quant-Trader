import json
import pytest
from ict_smc_quant import nested_stage1 as n
from test_fixed_probability_calibration import at,rows,run,fake


def check_plan(result,families=("logistic_regression",)):
    assert len(result["folds"])==3
    for f in result["folds"]:
        assert tuple(m["family"] for m in f["families"])==families
        assert f["training_n"]>=100 and f["calibration_n"]>=60 and f["outer_n"]==150
        assert all(len(f[k])==64 for k in ("training_sha256","calibration_sha256","outer_sha256"))
        for m in f["families"]:
            if not m["raw_scored"]:
                assert not m["calibrated_scored"] and m["outer_predictions_sha256"] is None
                assert all(v is None for v in m["outer_scores"].values())
                assert all(v is None for v in m["outer_reliability"].values())
    assert all(a["planned_outer_folds"]==3 and a["planned_outer_samples"]==450 for a in result["aggregates"].values())
    assert not any(result[k] for k in ("holdout_accessed","promotion_allowed","execution_authorized","calibration_verified"))
    json.dumps(result,allow_nan=False)


@pytest.mark.parametrize("name,index,status",[
    ("_fit",1,"base_fit_failed"),("_weights",1,"base_weights_failed"),
    ("_prob",1,"calibration_probability_failed"),("_weights",2,"calibration_weights_failed"),
    ("_fit_sigmoid",1,"calibrator_fit_failed"),("_prob",2,"outer_probability_failed"),
    ("_weights",3,"outer_weights_failed"),("_apply_sigmoid",1,"calibrator_apply_failed"),
    ("_calib_scores",1,"outer_scores_failed"),("_calib_scores",4,"outer_scores_failed"),
    ("binary_reliability_report",4,"outer_scores_failed"),
])
def test_failure_stage_retains_all_folds_and_no_partial_score(monkeypatch,name,index,status):
    fake(monkeypatch)
    real=getattr(n,name)
    calls=0
    def fail_once(*args):
        nonlocal calls
        calls+=1
        if calls==index:raise RuntimeError("private failure detail")
        return real(*args)
    monkeypatch.setattr(n,name,fail_once)
    result=run(rows())
    check_plan(result)
    assert result["folds"][0]["families"][0]["status"]==status
    assert len(result["outer_predictions"])==300
    assert all(r["outer_start"]!=at(500).isoformat() for r in result["outer_predictions"])
    assert not result["aggregates"]["logistic_regression"]["predictive_calibration_diagnostic_pass"]
    assert "private failure detail" not in json.dumps(result)


@pytest.mark.parametrize("stage,index",[
    ("_fit",1),("_fit",3),("_weights",2),("_prob",2),("_fit_sigmoid",2),
    ("_apply_sigmoid",2),("_calib_scores",3),
])
def test_memory_pressure_stops_all_remaining_families_and_folds(monkeypatch,stage,index):
    fake(monkeypatch)
    real=getattr(n,stage)
    calls=0
    def fail(*args):
        nonlocal calls
        calls+=1
        if calls==index:raise MemoryError("private pressure detail")
        return real(*args)
    monkeypatch.setattr(n,stage,fail)
    families=("logistic_regression","random_forest_classifier")
    result=run(rows(),families=families)
    check_plan(result,families)
    assert calls==index
    states=[m["status"] for f in result["folds"] for m in f["families"]]
    at_failure=states.index("resource_deferred")
    assert all(s=="raw_and_calibrated_scored" for s in states[:at_failure])
    assert states[at_failure+1:]==["resource_not_attempted"]*(5-at_failure)
    assert len(result["outer_predictions"])==150*at_failure
    assert all(not a["predictive_calibration_diagnostic_pass"] for a in result["aggregates"].values())


def test_actual_typed_guard_stops_before_remaining_model_builds(monkeypatch):
    calls=[]
    monkeypatch.setattr(n,"detect",lambda:None)
    def budget(_):
        calls.append(1)
        return {"training_allowed":False}
    monkeypatch.setattr(n,"budget",budget)
    monkeypatch.setattr(n,"build",lambda *a,**kw:pytest.fail("guard must not construct model"))
    families=("logistic_regression","random_forest_classifier")
    result=run(rows(),families=families)
    check_plan(result,families)
    states=[m["status"] for f in result["folds"] for m in f["families"]]
    assert calls==[1]
    assert states==["resource_guard_deferred"]+["resource_not_attempted"]*5
    assert not result["outer_predictions"]


def test_error_text_cannot_impersonate_resource_guard(monkeypatch):
    fake(monkeypatch)
    real=n._fit
    calls=0
    def fit(*args):
        nonlocal calls
        calls+=1
        if calls==1:raise RuntimeError("resource guard deferred independent fit")
        return real(*args)
    monkeypatch.setattr(n,"_fit",fit)
    result=run(rows())
    check_plan(result)
    assert calls==3
    assert result["folds"][0]["families"][0]["status"]=="base_fit_failed"
    assert len(result["outer_predictions"])==300


@pytest.mark.parametrize("error",[KeyboardInterrupt,SystemExit])
def test_explicit_abort_propagates(monkeypatch,error):
    def stop(*args):raise error()
    monkeypatch.setattr(n,"_fit",stop)
    with pytest.raises(error):run(rows())
