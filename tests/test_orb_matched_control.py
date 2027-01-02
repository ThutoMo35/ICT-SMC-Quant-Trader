from datetime import date,datetime,timedelta,timezone
from dataclasses import replace
import pytest
from ict_smc_quant.orb_matched_control import (
    ARMS, replay_matched_day, summarize_matched_days, matched_days,
)
from ict_smc_quant.tick_data import TickQuote

DAY=date(2024,1,8)
T=datetime(2024,1,8,6,tzinfo=timezone.utc)

def fixture(day=DAY, *,instrument="EURUSD",flat=False):
    from zoneinfo import ZoneInfo
    start=datetime.combine(day,datetime.min.time(),ZoneInfo("Europe/London")).astimezone(timezone.utc)+timedelta(hours=6)
    for i in range(333):
        ts=start+timedelta(minutes=i)
        # Explicit synthetic continuous quotes. Every third tick differs;
        # sustained higher drift after London opening range.
        mid=1.1 if flat else 1.1+((i%5)-2)*.00001+max(0,i-151)*.00003
        yield TickQuote(instrument,"fixture",ts,mid-.00001,mid+.00001,0.,0.,i,"a"*64)

def test_matched_real_time_and_cost_contract():
    rows=list(fixture())
    result=replay_matched_day(rows,day=DAY,instrument="EURUSD",source_id="fixture")
    assert result["status"]=="complete" and set(result["arms"])==set(ARMS)
    r=result["arms"]["orb_london"]
    assert r["status"]=="trade"
    issued=datetime.fromisoformat(r["signal_available_at"])
    entered=datetime.fromisoformat(r["base"]["entry_at"])
    assert issued>=datetime(2024,1,8,8,45,tzinfo=timezone.utc)
    assert entered>=issued+timedelta(seconds=1)
    assert r["base"]["entry_spread_bps"]>0
    assert r["stress"]["entry_spread_bps"]>r["base"]["entry_spread_bps"]
    assert not result["execution_authorized"]

def test_missing_common_window_drops_whole_day():
    rows=list(fixture()); del rows[22]
    r=replay_matched_day(rows,day=DAY,instrument="EURUSD",source_id="fixture")
    assert r["status"]=="incomplete" and r["arms"]=={}

def test_no_signal_is_zero_opportunity_not_trade():
    r=replay_matched_day(list(fixture(flat=True)),day=DAY,instrument="EURUSD",source_id="fixture")
    assert r["status"]=="complete"
    assert all(a["status"]=="no_signal" and a["base"]["net_bps"]==0 for a in r["arms"].values())
    s=summarize_matched_days([r],instrument="EURUSD")
    assert s["metrics"]["base"]["orb_london"]["trades"]==0
    assert s["metrics"]["base"]["orb_london"]["profit_factor"] is None
    assert s["status"]=="inconclusive" and not s["promotion_allowed"]

def test_scope_and_clock_are_strict():
    rows=list(fixture())
    with pytest.raises(ValueError):replay_matched_day(rows[:-1]+[replace(rows[-1],source_id="other")],day=DAY,instrument="EURUSD",source_id="fixture")
    with pytest.raises(ValueError):replay_matched_day(rows[:10]+[rows[9]]+rows[10:],day=DAY,instrument="EURUSD",source_id="fixture")
    # DST changes clock, not local London opening rule.
    summer=date(2024,7,8)
    r=replay_matched_day(list(fixture(summer)),day=summer,instrument="EURUSD",source_id="fixture")
    assert r["status"]=="complete"
    assert datetime.fromisoformat(r["arms"]["orb_london"]["signal_available_at"]).hour<9

def test_day_generator_missing_dates_and_reject_duplicate_summary():
    rows=matched_days(fixture(),instrument="EURUSD",source_id="fixture",start=DAY,end=DAY+timedelta(days=2))
    assert [r["status"] for r in rows]==["complete","incomplete"]
    with pytest.raises(ValueError):summarize_matched_days([rows[0],rows[0]],instrument="EURUSD")

def test_bootstrap_week_blocks_reproducible_and_underpowered():
    rows=[]
    for i in range(8):
        day=DAY+timedelta(days=7*i)
        rows.append(replay_matched_day(list(fixture(day)),day=day,instrument="EURUSD",source_id="fixture"))
    a=summarize_matched_days(rows,instrument="EURUSD")
    b=summarize_matched_days(rows,instrument="EURUSD")
    assert a==b and a["calendar_weeks"]==8
    assert a["contrasts"]["base"]["orb_vs_zero"]["lower_bound_bps"] is not None
    assert a["status"]=="inconclusive" and not a["promotion_allowed"]


def test_expected_calendar_cannot_hide_missing_days():
    r=replay_matched_day(list(fixture()),day=DAY,instrument="EURUSD",source_id="fixture")
    with pytest.raises(ValueError):
        summarize_matched_days([r],instrument="EURUSD",expected_epochs=[(DAY,DAY+timedelta(days=2))])
    s=summarize_matched_days([r],instrument="EURUSD",expected_epochs=[(DAY,DAY+timedelta(days=1))])
    assert s["planned_calendar_verified"] and s["status"]=="inconclusive"


def test_protection_replay_cannot_use_signal_candle_price_as_entry():
    rows=list(fixture())
    r=replay_matched_day(rows,day=DAY,instrument="EURUSD",source_id="fixture")
    arm=r["arms"]["orb_london"]
    available=datetime.fromisoformat(arm["signal_available_at"])
    entry=datetime.fromisoformat(arm["base"]["entry_at"])
    assert entry>available
    q=next(q for q in rows if q.timestamp==entry)
    expected=q.ask if arm["direction"]==1 else q.bid
    assert arm["base"]["entry"]==expected
