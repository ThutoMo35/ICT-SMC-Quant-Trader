from datetime import datetime, timedelta, timezone
import json
import pytest
from ict_smc_quant.prospective_benchmark import issue,resolve,cycle,verify,DAY_MS,signals

T=datetime(2026,1,1,12,tzinfo=timezone.utc)
def ms(t):return int(t.timestamp()*1000)
def price(at,bid=100,ask=100.1,symbol="EURUSD"):
    return {"received_ms":ms(at),"data":{"symbol":symbol,"bid":bid,"ask":ask,"timestamp":ms(at)-1000}}
def hist(at=T):
    first=ms(at.replace(hour=0))-300*DAY_MS
    return {"symbol":"EURUSD","next_offset":None,"results":[{"t":first+i*DAY_MS,"o":100+i*.1,"h":101+i*.1,"l":99+i*.1,"c":100+i*.1} for i in range(301)]}
def b():
    return issue("EURUSD",hist(),price(T),now=T)
def test_completed_bars_only_and_deterministic():
    r=b();h=hist();h["results"][-1]["c"]=999999
    assert signals(h,symbol="EURUSD",now=T)==r["signal"]
    assert r["signal"]["directions"]=={"ema50_200":1,"momentum252":1}
    assert not r["strategy_qualified"] and not r["order_authority"]
def test_outcome_is_future_executable_side_with_stress():
    r=b();assert resolve(r,price(T),now=T)["status"]=="not_due"
    now=T+timedelta(hours=25);out=resolve(r,price(now,101,101.2),now=now)
    gross=(101-100.1)/100.1*10000
    assert out["scores"]["ema50_200"]["quote_to_quote_bps"]==pytest.approx(gross)
    assert out["scores"]["ema50_200"]["stressed_bps"]==pytest.approx(gross-20-25/24)
    assert resolve(r,None,now=T+timedelta(hours=31))["status"]=="missed_outcome_window"
def test_invalid_source_times_and_tamper():
    r=b()
    with pytest.raises(ValueError):issue("EURUSD",hist(),price(T-timedelta(seconds=20)),now=T)
    with pytest.raises(ValueError):issue("EURUSD",hist(),price(T,symbol="XAUUSD"),now=T)
    r["signal"]["directions"]["ema50_200"]=-1
    with pytest.raises(ValueError):verify(r)
def test_gap_and_duplicate_rejected():
    h=hist();h["results"].pop(100);h["results"].pop(100);h["results"].pop(100);h["results"].pop(100)
    with pytest.raises(ValueError):signals(h,symbol="EURUSD",now=T)
def test_persistent_once_per_day_and_no_rewrite(tmp_path):
    inputs={"EURUSD":{"history":hist(),"quote":price(T)}}
    cycle(tmp_path,inputs,now=T)
    path=next(tmp_path.glob("issue-*.json"));before=path.read_bytes()
    cycle(tmp_path,inputs,now=T)
    assert path.read_bytes()==before and len(list(tmp_path.glob("issue-*.json")))==1
    cycle(tmp_path,{},now=T+timedelta(hours=31))
    assert len(list(tmp_path.glob("outcome-*.json")))==1
    cycle(tmp_path,{},now=T+timedelta(hours=32))
    assert len(list(tmp_path.glob("outcome-*.json")))==1

def test_short_uses_ask_to_close_and_does_not_overlap(tmp_path):
    h=hist()
    for i,row in enumerate(h["results"]):
        row.update(o=200-i*.1,h=201-i*.1,l=199-i*.1,c=200-i*.1)
    r=issue("EURUSD",h,price(T),now=T)
    assert r["signal"]["directions"]=={"ema50_200":-1,"momentum252":-1}
    now=T+timedelta(hours=25)
    result=resolve(r,price(now,98,98.2),now=now)
    assert result["scores"]["ema50_200"]["quote_to_quote_bps"]==pytest.approx(180)
    cycle(tmp_path,{"EURUSD":{"history":h,"quote":price(T)}},now=T)
    early=T+timedelta(hours=23)
    result=cycle(tmp_path,{"EURUSD":{"history":hist(early),"quote":price(early)}},now=early)
    assert {"symbol":"EURUSD","status":"prior_outcome_pending"} in result["results"]
    assert len(list(tmp_path.glob("issue-*.json")))==1
