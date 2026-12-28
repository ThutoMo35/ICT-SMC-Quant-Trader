import pytest
from ict_smc_quant.risk_metrics import build_trade_plan, ClosedTrade, performance_metrics, probability_of_ruin

def plan(**kw):
    args=dict(direction="long",entry=100,structural_invalidation=98,atr=1,account_equity=10000,risk_fraction=.005,target_r=3,round_trip_cost_per_unit=.2)
    args.update(kw)
    return build_trade_plan(**args)

@pytest.mark.parametrize("direction,invalidation",[("long",98),("short",102)])
def test_net_rr(direction,invalidation):
    p=plan(direction=direction,structural_invalidation=invalidation)
    assert p.reward_risk == pytest.approx(3)
    assert p.position_units*p.risk_per_unit == pytest.approx(50)

@pytest.mark.parametrize("kw",[{"entry":float("nan")},{"atr":float("inf")},{"trail_atr_multiple":0},{"structural_invalidation":100.01},{"entry":1,"structural_invalidation":.01},{"direction":"short","structural_invalidation":150}])
def test_bad_plan(kw):
    with pytest.raises(ValueError):
        plan(**kw)

@pytest.mark.parametrize("v",[float("nan"),float("inf"),-float("inf")])
def test_nonfinite_analytics(v):
    with pytest.raises(ValueError):
        performance_metrics([ClosedTrade(v)],100)
    with pytest.raises(ValueError):
        probability_of_ruin([ClosedTrade(v)],100,50,simulations=1)
