from datetime import datetime,timezone,timedelta
from dataclasses import replace
from ict_smc_quant.risk_boundary import *
T=datetime(2026,1,1,tzinfo=timezone.utc)
S=Snapshot("demo",T,10000,10000,10000,0,0,10000,True,False)
P=Proposal("demo","buy",100,99,10,1,1,1,100)
L=Limits(.005,.015,.05,5,5)
def check(p=P,s=S,l=L,now=T,mode="simulation"):
    return evaluate(p,s,l,now,mode=mode)
def test_safe_simulation(): assert check()==()
def test_live_disabled(): assert check(mode="live")==("execution_disabled",)
def test_stale(): assert check(now=T+timedelta(seconds=6))
def test_invalid_stop(): assert check(p=replace(P,stop=101))
def test_nan(): assert check(p=replace(P,quantity=float("nan")))
def test_kill(): assert check(s=replace(S,kill_switch=True))
def test_reserved(): assert "daily_loss" in check(s=replace(S,reserved_loss=149))
def test_excess(): assert "trade_risk" in check(p=replace(P,quantity=100))
