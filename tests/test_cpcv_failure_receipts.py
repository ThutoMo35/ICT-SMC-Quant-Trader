import json
from itertools import combinations
import pytest
from ict_smc_quant import combinatorial_validation as c
from ict_smc_quant import nested_stage1 as n
from test_combinatorial_validation import dataset,run


def assert_plan(result):
    splits=result["splits"]
    assert len(splits)==result["split_count"]==15
    next_path=[0]*6
    for i,(s,groups) in enumerate(zip(splits,combinations(range(6),2),strict=True)):
        assert s["split_id"]==i and s["test_groups"]==list(groups)
        assert s["group_path_assignment"]=={g:next_path[g] for g in groups}
        for g in groups:next_path[g]+=1
        assert len(s["training_sha256"])==len(s["test_sha256"])==64
        assert s["training_n"]>=100 and s["test_n"]==80
    assert next_path==[5]*6
    assert len(result["paths"])==5
    assert not any(result[k] for k in ("promotion_allowed","execution_authorized","holdout_accessed","forward_test"))
    json.dumps(result,allow_nan=False)


@pytest.mark.parametrize("stage,error",[
    ("fit",RuntimeError),("fit",ValueError),("weights",TypeError),("metrics",ValueError),
])
def test_split_failures_retain_complete_plan_and_independent_successes(monkeypatch,stage,error):
    pytest.importorskip("sklearn")
    real=getattr(c,"_"+stage)
    calls=0
    def fail_once(*args):
        nonlocal calls
        calls+=1
        if calls==3:raise error("private provider detail")
        return real(*args)
    monkeypatch.setattr(c,"_"+stage,fail_once)
    result=run(dataset())
    assert_plan(result)
    assert calls==15
    assert result["splits"][2]["status"]==stage+"_failed"
    assert result["splits"][2]["score"] is None and result["splits"][2]["prior_score"] is None
    assert all(s["status"]=="scored" for i,s in enumerate(result["splits"]) if i!=2)
    assert result["complete_paths"]<5 and result["path_score_distribution"] is None
    assert all(r["split_id"]!=2 for p in result["paths"] for r in p["predictions"])
    assert "private provider detail" not in json.dumps(result)


@pytest.mark.parametrize("stage",["fit","weights","metrics"])
@pytest.mark.parametrize("first",[0,3,14])
def test_resource_pressure_stops_further_attempts(monkeypatch,stage,first):
    pytest.importorskip("sklearn")
    real=getattr(c,"_"+stage)
    calls=0
    def fail(*args):
        nonlocal calls
        calls+=1
        if calls==first+1:raise MemoryError("private detail")
        return real(*args)
    monkeypatch.setattr(c,"_"+stage,fail)
    result=run(dataset())
    assert_plan(result)
    assert calls==first+1
    assert [s["status"] for s in result["splits"]]==["scored"]*first+["resource_deferred"]+["not_attempted"]*(14-first)
    assert result["path_score_distribution"] is None
    assert all(s["score"] is None for s in result["splits"][first:])
    assert all(r["split_id"]<first for p in result["paths"] for r in p["predictions"])


@pytest.mark.parametrize("family",["logistic_regression","neural_network"])
def test_real_resource_guard_records_deferred(monkeypatch,family):
    pytest.importorskip("sklearn")
    monkeypatch.setattr(n,"detect",lambda:None)
    monkeypatch.setattr(n,"budget",lambda _ : {"training_allowed":family=="neural_network","batch_size":32})
    monkeypatch.setattr(n,"build",lambda *_args,**_kwargs:pytest.fail("must not construct model"))
    from test_combinatorial_validation import at,boundaries
    from datetime import timedelta
    result=c.validate_cpcv(dataset(),boundaries=boundaries(),lockbox_start=at(240),embargo=timedelta(hours=2),family=family)
    assert_plan(result)
    assert [s["status"] for s in result["splits"]]==["resource_deferred"]+["not_attempted"]*14
    assert result["complete_paths"]==0


@pytest.mark.parametrize("error",[KeyboardInterrupt,SystemExit])
def test_explicit_abort_is_not_suppressed(monkeypatch,error):
    def stop(*args):raise error()
    monkeypatch.setattr(c,"_fit",stop)
    with pytest.raises(error):run(dataset())


def test_nonconvergence_has_explicit_receipt(monkeypatch):
    pytest.importorskip("sklearn")
    monkeypatch.setattr(c,"_fit",lambda *_:(None,False))
    result=run(dataset())
    assert_plan(result)
    assert all(s["status"]=="nonconverged" and s["score"] is None for s in result["splits"])
