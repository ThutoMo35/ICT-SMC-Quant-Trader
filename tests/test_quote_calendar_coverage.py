from datetime import timedelta
import pytest
from ict_smc_quant.quote_calendar_coverage import QuoteCalendarInterval, review_quote_gaps
from test_poi_development import START, archive, series

def evidence(begin,finish,state="closed",**changes):
    args=dict(instrument="XAUUSD",venue="SIM",source_id="fixture",
              start=START+timedelta(seconds=begin),end=START+timedelta(seconds=finish),
              available_at=START-timedelta(days=1),state=state,
              source_url="https://example.invalid/fixture-calendar",source_sha256="c"*64)
    args.update(changes)
    return QuoteCalendarInterval(**args)

def test_unknown_gap_not_a_scheduled_closure_or_outage():
    a=archive(series([0,30,180,210,840]))
    r=review_quote_gaps(a)
    assert r["calendar_status"]=="unavailable"
    assert r["gap_count"]==2
    assert r["milliseconds_by_state"]=={"unknown":779998}
    assert not r["execution_authorized"] and not r["bar_eligibility_changed"]

def test_mixed_gap_partition_and_open_is_not_proof_of_outage():
    a=archive(series([0,30,180,210,840]))
    r=review_quote_gaps(a,[evidence(31,100),evidence(100,160,"open")])
    assert r["calendar_status"]=="dated_evidence_supplied"
    g=r["gaps"][0]
    assert g["classification"]=="mixed"
    assert sum(s["milliseconds"] for s in g["segments"])==149999
    assert r["milliseconds_by_state"]=={"documented_closed":69000,"expected_quotes_missing":60000,"unknown":650998}

def test_closed_with_observation_is_contradiction_not_schedule_credit():
    a=archive(series([0,30,180,210,840]))
    r=review_quote_gaps(a,[evidence(20,170)])
    assert r["calendar_conflicts"]==1
    assert r["milliseconds_by_state"]=={"unknown":779998}

def test_fully_closed_and_open_gaps():
    a=archive(series([0,180,360,540,720,899]))
    r=review_quote_gaps(a,[evidence(.001,180),evidence(180.001,360,"open")])
    assert r["gaps"][0]["classification"]=="documented_closed"
    assert r["gaps"][1]["classification"]=="expected_quotes_missing"

@pytest.mark.parametrize("changes",[{"source_id":"other"},{"venue":"other"},{"instrument":"EURUSD"}])
def test_wrong_scope_cannot_explain_gap(changes):
    with pytest.raises(ValueError,match="scope"):
        review_quote_gaps(archive(series([0,180])),[evidence(1,170,**changes)])

@pytest.mark.parametrize("changes",[{"available_at":START+timedelta(seconds=2)},{"source_sha256":"x"*64},{"source_url":"http://unsafe.test"},{"state":"maybe"},{"start":START.replace(tzinfo=None)}])
def test_invalid_or_late_calendar_rejected(changes):
    with pytest.raises(ValueError):
        evidence(1,170,**changes)

def test_overlapping_calendar_intervals_rejected():
    with pytest.raises(ValueError,match="overlap"):
        review_quote_gaps(archive(series([0,180])),[evidence(1,170),evidence(160,179,"open")])

def test_archive_edges_and_empty_archive_are_explicit():
    r=review_quote_gaps(archive(series([120,780])))
    assert [g["kind"] for g in r["gaps"]]==["leading","internal","trailing"]
    empty=review_quote_gaps(archive([]))
    assert empty["gap_count"]==1
    assert empty["gaps"][0]["kind"]=="empty_archive"
    assert empty["milliseconds_by_state"]=={"unknown":900000}

def test_no_gap_at_exact_threshold():
    a=archive(series(range(0,900,60)))
    assert review_quote_gaps(a)["gap_count"]==0
