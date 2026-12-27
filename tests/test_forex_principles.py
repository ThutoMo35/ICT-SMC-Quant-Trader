import pytest
from ict_smc_quant.protection_plan import plan

@pytest.mark.parametrize("direction,invalid", [("bullish",99),("bearish",101)])
def test_net_reward(direction,invalid):
    p=plan(100,invalid,1,.1,direction,round_trip_cost=.25)
    assert p["net_reward_r"]==pytest.approx((2*p["risk_distance"]-.25)/(p["risk_distance"]+.25))
    assert p["net_reward_r"]<p["reward_r"]
    assert p["execution_authorized"] is False

def test_unknown_and_invalid_cost():
    assert plan(100,99,1,.1,"bullish")["net_reward_r"] is None
    with pytest.raises(ValueError):
        plan(100,99,1,.1,"bullish",round_trip_cost=-1)
