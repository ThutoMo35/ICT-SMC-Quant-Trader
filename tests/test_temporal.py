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
