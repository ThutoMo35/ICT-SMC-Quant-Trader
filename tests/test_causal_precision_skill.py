"""Executable closed-bar precision skill, independent synthetic fixtures."""
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from math import sin, pi

import pytest
from ict_smc_quant.contracts import MarketBar
from ict_smc_quant.structure_context import top_down_context, precision_entry_context
from ict_smc_quant.crt_orb import session_opening_context

AT = datetime(2026, 12, 28, 10, 47, tzinfo=timezone.utc)
M15_CLOSE = AT.replace(minute=45)
LATE = AT-timedelta(seconds=30)


def setup():
    def series(tf, step, last):
        result=[]
        for i in range(41):
            o=last-(41-i)*step
            v=100+.35*i+3*sin(i*pi/4)
            result.append(MarketBar("EURUSD","SIM",tf,o,o+step,v,v+1,v-1,v+.1))
        return result
    m15=series("M15",timedelta(minutes=15),M15_CLOSE)
    prior=m15[-21:-1]; lo=min(b.low for b in prior); hi=max(b.high for b in prior); v=m15[-2].close
    m15[-1]=replace(m15[-1],open=v,close=v+.05,low=lo-.1,high=min(hi-.1,v+.5))
    frames={tf:series(tf,step,last) for tf,step,last in [
        ("D1",timedelta(days=1),M15_CLOSE.replace(hour=0,minute=0)),
        ("H4",timedelta(hours=4),M15_CLOSE.replace(hour=8,minute=0)),
        ("H1",timedelta(hours=1),M15_CLOSE.replace(hour=10,minute=0)),
        ("M30",timedelta(minutes=30),M15_CLOSE.replace(minute=30))]}
    m1=[MarketBar("EURUSD","SIM","M1",AT-timedelta(minutes=i),AT-timedelta(minutes=i-1),100,101,99,100)
        for i in range(41,0,-1)]
    m1[-1]=replace(m1[-1],low=98)
    return m15,m1,frames


def test_real_aligned_skill_has_causal_receipt():
    m15,m1,frames=setup()
    p=precision_entry_context(m15,m1,as_of=AT,higher_timeframes=frames)
    assert p["status"]=="shadow_aligned" and p["direction"]=="bullish"
    assert p["skill_id"]=="ict_smc.precision_entry"
    assert p["rule_version"]=="precision-entry-shadow-v2"
    assert p["context_available_at"]==M15_CLOSE.isoformat()
    assert p["m1"]["available_at"]==AT.isoformat()
    assert set(p["dependency_available_at"])=={"D1","H4","H1","M30","M15","opening:london"}
    assert not p["execution_authorized"]


@pytest.mark.parametrize("frame",["D1","H4","H1","M30","M15"])
def test_delayed_earlier_bar_blocks_m1_trigger(frame):
    m15,m1,frames=setup()
    arr=m15 if frame=="M15" else frames[frame]
    arr[-8]=replace(arr[-8],received_at=LATE)
    top=top_down_context(m15,as_of=AT,higher_timeframes=frames)
    assert top["status"]=="shadow_aligned"  # structural agreement alone isn't sufficient
    assert top["timeframes"][frame]["available_at"]==LATE.isoformat()
    p=precision_entry_context(m15,m1,as_of=AT,higher_timeframes=frames)
    assert p["status"]=="abstain" and p["reason"]=="m1_trigger_precedes_context_confirmation"
    assert p["context_available_at"]==LATE.isoformat() and not p["execution_authorized"]


def test_late_latest_m15_receipt_cannot_retroactively_confirm_m1():
    m15,m1,frames=setup()
    m15[-1]=replace(m15[-1],received_at=LATE)
    p=precision_entry_context(m15,m1,as_of=AT,higher_timeframes=frames)
    assert p["status"]=="abstain"
    assert p["reason"]=="m1_trigger_precedes_context_confirmation"
    assert p["dependency_available_at"]["M15"]==LATE.isoformat()


def test_opening_range_and_directional_evidence_have_distinct_clocks():
    m15,_,_=setup()
    m15[-2]=replace(m15[-2],received_at=LATE)
    london=next(r for r in session_opening_context(m15,as_of=AT) if r["session"]=="london")
    assert london["bias"]=="bullish"
    assert london["range_available_at"]==datetime(2026,12,28,8,30,tzinfo=timezone.utc).isoformat()
    assert london["bias_available_at"]==LATE.isoformat()
    assert london["available_at"]==LATE.isoformat()


def test_delayed_m1_dependency_sets_true_availability():
    m15,m1,frames=setup()
    # Latest trigger receipt precedes as-of by 15s; a dependency arrives at as-of.
    m1[-1]=replace(m1[-1],timestamp=m1[-1].timestamp-timedelta(minutes=1),
                   received_at=AT-timedelta(seconds=15))
    # Preserve continuity by shifting every preceding timestamp/receipt one minute.
    m1[:-1]=[replace(b,timestamp=b.timestamp-timedelta(minutes=1),
                    received_at=b.received_at-timedelta(minutes=1)) for b in m1[:-1]]
    # Use a slightly earlier decision before the next M1 close becomes stale.
    at=AT-timedelta(microseconds=1)
    m1[-5]=replace(m1[-5],received_at=at)
    # M15 closed at 10:45; M1 trigger opens 10:45, still valid.
    p=precision_entry_context(m15,m1,as_of=at,higher_timeframes=frames)
    assert p["status"]=="shadow_aligned" and p["m1"]["available_at"]==at.isoformat()


def test_future_suffix_cannot_change_closed_decision():
    m15,m1,frames=setup()
    before=precision_entry_context(m15,m1,as_of=AT,higher_timeframes=frames)
    for data,step in [(m15,timedelta(minutes=15)),(m1,timedelta(minutes=1)),
                      (frames["H1"],timedelta(hours=1)),(frames["M30"],timedelta(minutes=30))]:
        prior=data[-1]; start=prior.timestamp+step
        data.append(replace(prior,timestamp=start,received_at=start+step,high=9999))
    assert precision_entry_context(m15,m1,as_of=AT,higher_timeframes=frames)==before


def test_runtime_uses_causal_skill_before_forecast_or_reservation():
    from ict_smc_quant.reservations import ReservationBook
    from ict_smc_quant.risk_boundary import Limits, Proposal, Snapshot
    from ict_smc_quant.runtime_feed import RuntimeFeed
    from ict_smc_quant.unified_runtime import UnifiedRuntime

    m15,m1,frames=setup()
    # Shift the fixture to avoid the independent percentage crash gate while
    # preserving its swing/raid geometry; align M1 with the M15 price scale.
    def shift(data,offset):
        return [replace(b,open=b.open+offset,high=b.high+offset,low=b.low+offset,close=b.close+offset) for b in data]
    m15=shift(m15,1000)
    m1=shift(m1,m15[-1].close-100)
    frames={tf:shift(data,1000) for tf,data in frames.items()}
    assert precision_entry_context(m15,m1,as_of=AT,higher_timeframes=frames)["status"]=="shadow_aligned"
    frames["H4"][-8]=replace(frames["H4"][-8],received_at=LATE)
    book=ReservationBook(Snapshot("paper",AT,10000,10000,10000,0,0,10000,True,False),
                         Limits(.005,.015,.05,1.,90.))
    rt=UnifiedRuntime(book,"EURUSD","SIM",quote_currency="USD",account_currency="USD",
                      max_spread=.2,round_trip_cost=1)
    class Forbidden:
        def events(self, **kwargs):
            pytest.fail("adapter invoked before causal skill gate")
    def forecast(*args):
        pytest.fail("forecast invoked before causal skill gate")
    entry=m15[-1].close
    result=RuntimeFeed(rt).closed_bars(Forbidden(),m15,now=AT,forecast=forecast,rates=[],
        proposal=Proposal("paper","buy",entry,entry-2,1,1,1,1,entry),target=entry+4,
        require_precision_entry=True,m1_bars=m1,higher_timeframes=frames)
    assert result["status"]=="abstain" and result["trace"]["reason"]=="precision_entry_unqualified"
    assert result["precision_entry_gate"]["reason"]=="m1_trigger_precedes_context_confirmation"
    assert book.snapshot.reserved_loss==0 and not rt.engine.events and not result["execution_authorized"]
