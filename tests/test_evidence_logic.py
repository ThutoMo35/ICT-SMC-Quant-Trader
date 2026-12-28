from datetime import datetime,timedelta,timezone
import pytest
from ict_smc_quant.evidence_logic import logic,strategy_masks,hard_gate_diagnostic
from ict_smc_quant.contracts import MarketBar
from ict_smc_quant.zone_logic_replay import limit_episode,STEP

def test_unknown_logic_and_hard_gate():
    assert logic("AND",True,None) is None
    assert logic("AND",False,None) is False
    assert logic("OR",False,None) is None
    assert logic("OR",True,None) is True
    assert logic("NOT",None) is None
    assert logic("XOR",True,None) is None
    assert logic("XOR",True,False) is True
    assert logic("XOR",True,True) is False
    assert not hard_gate_diagnostic({"broker":True,"risk":None})["all_explicit"]
    assert not hard_gate_diagnostic({"broker":True,"risk":True})["execution_authorized"]
    with pytest.raises(ValueError):strategy_masks(ob=False,fvg=True,pd=False,ote=True,ema=True,macd=False)
    for pd,ote in ((True,True),(True,False),(False,False),(None,None)):
        v=strategy_masks(ob=True,fvg=False,pd=pd,ote=ote,ema=False,macd=True)
        assert v["pd_or_ote"] is pd
def bar(i,o,h,l,c):
    t=datetime(2021,1,1,tzinfo=timezone.utc)+i*STEP
    return MarketBar("ETH","SIM","15m",t,t+STEP,o,h,l,c)
def test_limit_never_awards_same_bar_target_and_gap_is_adverse():
    b=[bar(0,101,105,99,104)]+[bar(i,100,101,99.5,100) for i in range(1,9)]
    # target 104 touched on fill bar; no target afterward, time exit.
    e=limit_episode(b,1,100,98,0)
    assert e["filled"] and e["reason"]=="time_exit" and e["price"]==100
    b[0]=bar(0,97,101,96,100)
    e=limit_episode(b,1,100,98,0)
    assert e["reason"]=="gap_stop" and e["price"]==97
    b[0]=bar(0,101,105,97,104)
    assert limit_episode(b,1,100,98,0)["reason"]=="entry_bar_stop"
def test_expired_limit_does_not_access_future():
    b=[bar(i,105,106,104,105) for i in range(4)]
    assert not limit_episode(b,1,100,98,0)["filled"]
