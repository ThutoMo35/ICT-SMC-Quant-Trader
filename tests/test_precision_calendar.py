from datetime import datetime, timezone, timedelta
from dataclasses import replace
from ict_smc_quant.contracts import MarketBar
from ict_smc_quant.crt_orb import session_opening_context
from ict_smc_quant.macro_calendar import calendar_context
from ict_smc_quant.structure_context import precision_entry_context

T=datetime(2026,12,28,8,tzinfo=timezone.utc)
M=timedelta(minutes=15)

def bars():
    return [MarketBar("EURUSD","SIM","M15",T+i*M,T+(i+1)*M,100,101,99,100) for i in range(4)]

def london(r):
    return next(x for x in r if x["session"]=="london")

def test_opening_levels_before_breakout_and_false_break():
    b=bars()
    assert london(session_opening_context(b,as_of=T+M))["state"]=="forming"
    x=london(session_opening_context(b,as_of=T+2*M))
    assert (x["state"],x["high"],x["low"])==("range_complete",101,99)
    b[2]=replace(b[2],high=102)
    x=london(session_opening_context(b,as_of=T+3*M))
    assert (x["state"],x["bias"])==("high_sweep_rejection","bearish")
    b[2]=replace(b[2],close=102,high=103)
    b[3]=replace(b[3],close=102,high=103)
    assert london(session_opening_context(b,as_of=T+3*M))["bias"]=="neutral"
    x=london(session_opening_context(b,as_of=T+4*M))
    assert x["bias"]=="bullish" and x["state"]=="accepted_above"
    assert london(session_opening_context(b[1:],as_of=T+4*M))["state"]=="missing_opening_bars"

def snapshot():
    return dict(provider="impact_economic_calendar",retrieved_at=T.isoformat(),requested_countries=["US","EU"],
                data=dict(start_date="2026-12-28",end_date="2026-12-29",count=1,releases=[
                    dict(release_id="x",time_utc=(T+timedelta(minutes=20)).isoformat(),country="US",
                         name="FOMC Minutes",status="scheduled",actual=10,consensus_forecast=3)]))

def test_news_gate_no_future_actual_and_no_direction():
    s=snapshot();r=calendar_context(s,as_of=T,instrument="EURUSD")
    assert r["status"]=="provider_observation" and not r["paper_review_clear"]
    assert r["blackout"][0]["actual"] is None and r["blackout"][0]["direction"]=="not_inferred"
    assert not r["calendar_verified"] and not r["execution_authorized"]
    assert calendar_context(s,as_of=T+timedelta(minutes=16),instrument="EURUSD")["status"]=="stale_or_future_calendar"
    assert not calendar_context(s,as_of=T,instrument="GBPUSD")["paper_review_clear"]
    s["data"]["count"]=2
    assert not calendar_context(s,as_of=T,instrument="EURUSD")["paper_review_clear"]

def test_precision_requires_m1_and_never_authorizes():
    r=precision_entry_context(bars(),[],as_of=T+4*M)
    assert r["reason"]=="m1_warmup_or_missing" and not r["execution_authorized"]


def test_m1_confirmation_must_follow_m15_and_match_bias(monkeypatch):
    import ict_smc_quant.structure_context as module
    at=T+timedelta(hours=2)
    center=[MarketBar("EURUSD","SIM","M1",at-timedelta(minutes=i),at-timedelta(minutes=i-1),100,101,99,100) for i in range(41,0,-1)]
    center[-1]=replace(center[-1],low=98)
    confirmation=(at-timedelta(minutes=5)).isoformat()
    top=dict(instrument="EURUSD",venue="SIM",status="shadow_aligned",direction="bullish",
             timeframes={**{tf:{"status":"shadow","trend":1,"available_at":confirmation} for tf in ("D1","H4","H1","M30")},
                         "M15":{"status":"shadow","last_open":(at-timedelta(minutes=20)).isoformat(),"available_at":confirmation}},
             opening_ranges=[{"session":"london","bias":"bullish","bias_available_at":confirmation}])
    monkeypatch.setattr(module,"top_down_context",lambda *args,**kwargs:top)
    result=module.precision_entry_context([],center,as_of=at)
    assert result["status"]=="shadow_aligned" and result["direction"]=="bullish"
    top["timeframes"]["M15"]["last_open"]=(at-timedelta(minutes=15)).isoformat()
    assert module.precision_entry_context([],center,as_of=at)["reason"]=="m1_trigger_precedes_m15_confirmation"
    top["timeframes"]["M30"]["trend"]=-1
    assert module.precision_entry_context([],center,as_of=at)["reason"]=="m30_unqualified"
