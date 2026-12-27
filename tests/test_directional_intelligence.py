import pytest
from ict_smc_quant.directional_intelligence import decide, profile_direction

@pytest.mark.parametrize("side,action", [(1,"BUY"),(-1,"SELL")])
def test_direction(side,action):
    args=dict(ict_direction=side,profile_direction=side,fundamental_direction=0,
              probability=.6,reward_r=2,loss_r=1,cost_r=.1,uncertainty_r=.1,
              fresh=True,news_clear=True)
    assert decide(**args)["action"]==action
    assert decide(**args)["execution_authorized"] is False
    for change in (dict(fresh=False),dict(news_clear=False),dict(profile_direction=-side),
                   dict(fundamental_direction=-side),dict(probability=.1)):
        assert decide(**(args|change))["action"]=="ABSTAIN"
    assert decide(**(args|dict(position=-side)))["action"]=="EXIT_REVIEW"
    assert decide(**(args|dict(position=side)))["action"]=="HOLD"
    with pytest.raises(ValueError):
        decide(**(args|dict(probability=float("nan"))))

def test_profile():
    args=dict(previous_close=100,close=100,high=101,low=98,val=99,vah=102,
              accepted_above=False,accepted_below=False)
    assert profile_direction(**args)==1
    assert profile_direction(**(args|dict(low=99,high=103)))==-1
    assert profile_direction(**(args|dict(high=103)))==0
