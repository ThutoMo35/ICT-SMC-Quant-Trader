import json
import math
import builtins

import numpy as np
import pytest
from sklearn.covariance import ledoit_wolf

from ict_smc_quant.risk_advanced import covariance_shrinkage_review, shared_block_basic_lower_bounds
from ict_smc_quant.validation import selection_bias_report


def rows(seed=11,n=63,k=7):
    rng=np.random.default_rng(seed)
    x=rng.normal(0,.01,(n,k))
    x[:,1]+=.7*x[:,0]
    return {"c"+str(j):x[:,j].tolist() for j in range(k)}


def test_ledoit_wolf_scale_and_signed_projection_matches_sklearn():
    paths=rows();w={k:0. for k in paths};w["c0"]=.5;w["c1"]=-.5
    r=covariance_shrinkage_review(paths,weights=w,target_daily_volatility=.005)
    x=np.array([paths[k] for k in sorted(paths)]).T
    vv=np.array([w[k] for k in sorted(paths)])
    cov,alpha=ledoit_wolf(x,assume_centered=False)
    assert r["sample_daily_variance"]==pytest.approx(np.var(x@vv,ddof=1))
    assert r["ledoit_wolf_variance"]==pytest.approx(vv@cov@vv*len(x)/(len(x)-1))
    assert r["ledoit_wolf_fraction"]==pytest.approx(alpha)
    assert r["worst_alignment_volatility"]==pytest.approx(sum(abs(v)*sd for v,sd in zip(vv,x.std(axis=0,ddof=1))))
    assert 0<=r["down_only_scale"]<=r["sample_only_scale"]<=1 and r["execution_authorized"] is False
    json.dumps(r,allow_nan=False)


def test_singular_duplicate_sample_cannot_reduce_conservative_risk():
    a=[.01,-.01,.02,-.02]*20
    r=covariance_shrinkage_review({"a":a,"b":a},target_daily_volatility=.005)
    assert r["sample_rank"]==1 and r["sample_condition_number"] is None
    assert r["ledoit_wolf_variance"]<r["sample_daily_variance"]
    assert r["conservative_daily_variance"]>=r["sample_daily_variance"]
    assert r["down_only_scale"]<=r["sample_only_scale"]
    h=covariance_shrinkage_review({"long":a,"short":a},
           weights={"long":.5,"short":-.5},target_daily_volatility=.005)
    assert h["sample_daily_variance"]==pytest.approx(0)
    assert h["worst_alignment_volatility"]>0
    assert h["sample_only_scale"] is None and h["down_only_scale"]==0.


def test_optional_dependency_unavailable_never_creates_risk_room(monkeypatch):
    original=builtins.__import__
    def reject(name,*args,**kwargs):
        if name=="sklearn.covariance":
            raise ImportError("fixture optional dependency missing")
        return original(name,*args,**kwargs)
    monkeypatch.setattr(builtins,"__import__",reject)
    r=covariance_shrinkage_review(rows(),target_daily_volatility=.005)
    assert r["status"]=="optional_ml_unavailable" and r["down_only_scale"]==0
    stress=selection_bias_report(rows())["covariance_stress"]
    assert stress["sample_daily_volatility"] is not None
    assert stress["data_driven_shrinkage"]["status"]=="optional_ml_unavailable"


def test_unqualified_bounds_missing_and_invalid_scope():
    assert covariance_shrinkage_review({"a":[0.]*29,"b":[0.]*29})["status"]=="insufficient_observations"
    assert covariance_shrinkage_review({"a":[0.]*50,"b":[0.]*50})["status"]=="all_paths_constant"
    r=covariance_shrinkage_review({"a":[0.]*40,"b":[.01,-.01]*20},target_daily_volatility=.005)
    assert r["constant_paths"]==["a"] and r["status"]=="computed_with_constant_paths" and r["down_only_scale"]==0
    for paths in ({"a":[.1]*30,"b":[.1]*31},{"a":[True]*30,"b":[.1]*30},{"a":[float("nan")]*30,"b":[.1]*30}):
        with pytest.raises(ValueError):covariance_shrinkage_review(paths)
    for w in ({"c0":1},{"c0":2,**{"c"+str(i):0 for i in range(1,7)}}, {k:0 for k in rows()}):
        with pytest.raises(ValueError):covariance_shrinkage_review(rows(),weights=w)
    with pytest.raises(ValueError):covariance_shrinkage_review(rows(),target_daily_volatility=True)
    assert covariance_shrinkage_review({"a":[0.]*5001,"b":[0.]*5001})["status"]=="above_diagnostic_sample_limit"


def test_existing_selection_stress_integrates_shrinkage_not_approval():
    paths=rows()
    report=selection_bias_report(paths)
    s=report["covariance_stress"];r=s["data_driven_shrinkage"]
    assert r["sample_daily_volatility"]==pytest.approx(s["sample_daily_volatility"])
    assert r["fixed_diagonal_shrinkage_volatility"]==pytest.approx(s["diagonal_shrink_25pct_volatility"])
    assert r["execution_authorized"] is False and r["promotion_allowed"] is False


def test_shared_block_bootstrap_preserves_common_draws_and_missing_scope():
    keys=[i//10 for i in range(120)]
    v=[[math.sin(i),2*math.sin(i)+1] for i in range(120)]
    r=shared_block_basic_lower_bounds(keys,v,minimum_observations=100,minimum_blocks=10,draws=5000,seed=17321)
    assert r==shared_block_basic_lower_bounds(keys,v,minimum_observations=100,minimum_blocks=10,draws=5000,seed=17321)
    assert r["blocks"]==12 and r["observations"]==120 and r["critical"]>=0
    assert r["means"][1]==pytest.approx(2*r["means"][0]+1)
    assert r["means"][0]-r["lowers"][0]==pytest.approx(r["means"][1]-r["lowers"][1])
    with pytest.raises(ValueError):shared_block_basic_lower_bounds([1,2,1],[[1.],[2.],[3.]])
    with pytest.raises(ValueError):shared_block_basic_lower_bounds([1,2],[[1.],[float("nan")]])
