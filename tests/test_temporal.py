from datetime import datetime, timezone
import pytest
from ict_smc_quant.temporal import temporal_context

def at(y,m,d,h,minute=0):
    return datetime(y,m,d,h,minute,tzinfo=timezone.utc)

def test_london_dst():
    assert "london" not in temporal_context(at(2026,1,5,7)).sessions
    assert "london" in temporal_context(at(2026,7,6,7)).sessions

def test_new_york_dst():
    assert "new_york" not in temporal_context(at(2026,1,5,12)).sessions
    assert "new_york" in temporal_context(at(2026,7,6,12)).sessions

def test_year_rollover():
    c = temporal_context(at(2026,12,31,23),"Africa/Gaborone")
    assert (c.year,c.month,c.day,c.quarter)==(2027,1,1,1)

def test_overlap():
    assert temporal_context(at(2026,7,6,13)).session_overlap

def test_weekend():
    assert temporal_context(at(2026,1,9,22)).fx_weekend
    assert temporal_context(at(2026,1,10,12)).sessions == ()
    assert not temporal_context(at(2026,1,11,22)).fx_weekend

def test_naive_rejected():
    with pytest.raises(ValueError):
        temporal_context(datetime(2026,1,1))

def test_replay_deterministic():
    t = at(2026,7,6,8)
    assert temporal_context(t)==temporal_context(t)
    assert not temporal_context(t).broker_calendar_verified


def test_session_boundaries_are_dst_aware_and_informational():
    from ict_smc_quant.temporal import session_schedule, opening_session_active
    winter=session_schedule(at(2026,1,5,8))
    summer=session_schedule(at(2026,7,6,7))
    w=next(x for x in winter['sessions'] if x['name']=='london')
    s=next(x for x in summer['sessions'] if x['name']=='london')
    assert w['open_utc'].endswith('08:00:00+00:00') and w['active']
    assert s['open_utc'].endswith('07:00:00+00:00') and s['active']
    assert w['close_local'].endswith('19:00:00+02:00')
    assert s['close_local'].endswith('18:00:00+02:00')
    assert not summer['broker_calendar_verified'] and not summer['execution_authorized']
    assert opening_session_active(at(2026,7,6,12,30))
    assert not opening_session_active(at(2026,7,4,8))


def test_forex_flags_follow_canonical_clock_instead_of_fixed_utc():
    from ict_smc_quant.data_pipeline import forex_session_flags
    assert not forex_session_flags(at(2026,1,5,7))['london']
    assert forex_session_flags(at(2026,7,6,7))['london']
    assert forex_session_flags(at(2026,7,6,21))['rollover_block']
    assert not forex_session_flags(at(2026,7,6,22))['rollover_block']
