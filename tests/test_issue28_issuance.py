"""Inert fixture-only observation/issuance tests. Never create real cohort records."""
import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path

import pytest

from ict_smc_quant import issue28_issuance as obs

PERIOD = 900000
BASE = 1800000000000 // PERIOD * PERIOD
RECEIVED = BASE + 2000


def envelope(received=RECEIVED, signal=True):
    current = received // PERIOD * PERIOD
    rows = []
    for i in range(100):
        t = current - (99-i)*PERIOD
        values = [100, 101, 99, 100]
        if signal and BASE-PERIOD <= t <= BASE+PERIOD:
            inc=2*((t-BASE)//PERIOD+1)
            values=[100,105+inc,99,104+inc]
        rows.append([t,*map(str,values),"2",t+PERIOD-1,"200",10,"1","100","0"])
    return {"symbol":"BTCUSDT","venue":"BINANCE_FUTURES_USDM","interval":"15m",
            "received_ms":received,"rows":rows}


class Clock:
    def __init__(self, *times):
        self.times=iter(times)
    def __call__(self):
        return next(self.times)


def make(tmp_path):
    return obs.Issue28Ledger(tmp_path / obs.FIXTURE_DB, fixture=True)


def issue(ledger, value=None, times=None):
    return ledger._observe_fixture(value or envelope(), Clock(*(times or [RECEIVED+100,RECEIVED+200,RECEIVED+300])))


def test_real_scanner_fixture_candidate_and_immutable_receipt(tmp_path):
    ledger=make(tmp_path)
    result=issue(ledger)
    assert result["status"]=="confirmed"
    body=result["observation"]
    assert body["cohort"]==obs.FIXTURE_COHORT and body["prospective"] is False
    assert body["order_authority"] is False and body["actual_fills"]==0
    assert body["entry_open_ms"]==BASE+PERIOD
    assert body["exit_close_ms"]==BASE+5*PERIOD-1
    assert body["latest_open_ms"]==BASE-PERIOD and len(body["closed_rows"])==99
    assert body["selected"]["direction"]=="bullish"
    assert body["selected"]["setup_type"]=="bos_continuation"
    assert body["selected"]["evidence_score"]==65
    assert body["scanner_sha256"]==obs.SCANNER_SHA256
    assert set(body["supporting_source_sha256"])=={"parser","contracts","issuance"}
    assert all(len(x)==64 for x in body["supporting_source_sha256"].values())
    assert body["scanner_config"]["lookback"]==20
    assert body["receipt_id"]==obs.observation_digest(body)
    assert result["confirmation"]["commit_seen_ms"]==RECEIVED+300
    assert result["confirmation"]["commit_seen_ms"]<body["entry_open_ms"]
    assert ledger.records()==[result]
    reopened=make(tmp_path)
    assert reopened.records()==[result]


def test_no_signal_durable_and_duplicate_same_candle(tmp_path):
    ledger=make(tmp_path)
    r=issue(ledger,envelope(signal=False))
    assert r["status"]=="no_signal"
    assert r["observation"]["selected"] is None and r["observation"]["entry_open_ms"] is None
    dup=issue(ledger,envelope(signal=False))
    assert dup["status"]=="duplicate_candle" and len(ledger.records())==1


def test_distinct_candle_cannot_create_overlap_before_settlement(tmp_path):
    ledger=make(tmp_path)
    assert issue(ledger)["status"]=="confirmed"
    later=RECEIVED+PERIOD
    r=issue(ledger,envelope(later),[later+100,later+200,later+300])
    assert r["status"]=="prior_candidate_pending"
    assert r["observation"]["selected"] is not None
    assert r["observation"]["entry_open_ms"] is None
    assert len(ledger.records())==2


def test_commit_crosses_open_is_missed_not_retimed(tmp_path):
    ledger=make(tmp_path)
    r=issue(ledger,times=[RECEIVED+100,RECEIVED+200,BASE+PERIOD])
    assert r["status"]=="missed_commit_deadline"
    assert r["observation"]["entry_open_ms"]==BASE+PERIOD
    assert r["confirmation"]["commit_seen_ms"]==BASE+PERIOD
    assert make(tmp_path).records()[0]["status"]=="missed_commit_deadline"


def test_crash_after_prepare_does_not_backdate_confirmation(tmp_path):
    ledger=make(tmp_path)
    def interrupted_clock():
        yield RECEIVED+100
        yield RECEIVED+200
        raise RuntimeError("simulated crash")
    it=interrupted_clock()
    with pytest.raises(RuntimeError,match="crash"):
        ledger._observe_fixture(envelope(),lambda:next(it))
    reopened=make(tmp_path)
    assert reopened.records()[0]["status"]=="unconfirmed"
    next_time=RECEIVED+2*PERIOD
    result=issue(reopened,envelope(next_time),[next_time+100,next_time+200,next_time+300])
    assert result["status"]=="prior_candidate_pending"
    assert reopened.records()[0]["status"]=="unconfirmed"
    assert reopened.records()[0]["confirmation"] is None


@pytest.mark.parametrize("mutate",[
    lambda e:e.update(symbol="ETHUSDT"),
    lambda e:e.update(venue="BINANCE_SPOT"),
    lambda e:e.update(interval="1h"),
    lambda e:e.update(received_ms=True),
    lambda e:e.update(received_ms=RECEIVED+200),
    lambda e:e["rows"].pop(0),
    lambda e:e["rows"].__setitem__(50,e["rows"][49]),
    lambda e:e["rows"][50].__setitem__(0,e["rows"][50][0]+1),
    lambda e:e["rows"][50].__setitem__(1,"NaN"),
    lambda e:e["rows"][50].__setitem__(2,"1"),
    lambda e:e["rows"][50].__setitem__(8,1.5),
    lambda e:e["rows"][50].__setitem__(5,10**1000),
    lambda e:e["rows"][-1].__setitem__(0,BASE+PERIOD),
    lambda e:e.update(secret="not permitted"),
])
def test_invalid_batch_never_inserts(tmp_path,mutate):
    ledger=make(tmp_path)
    e=envelope();mutate(e)
    with pytest.raises(ValueError):
        issue(ledger,e)
    assert ledger.records()==[]


def test_stale_transport_or_latest_closed_candle_rejected(tmp_path):
    ledger=make(tmp_path)
    with pytest.raises(ValueError,match="stale"):
        issue(ledger,times=[RECEIVED+16000])
    e=envelope();e["rows"]=[list(r) for r in envelope(RECEIVED-2*PERIOD)["rows"]]
    with pytest.raises(ValueError,match="latest"):
        issue(ledger,e)
    assert ledger.records()==[]


def test_clock_crosses_candle_during_scan_rejected_before_prepare(tmp_path):
    ledger=make(tmp_path)
    near_boundary=BASE+PERIOD-100
    with pytest.raises(ValueError,match="latest"):
        issue(ledger,envelope(near_boundary),[near_boundary+20,BASE+PERIOD+1500])
    assert ledger.records()==[]


def test_clock_rollback_after_commit_never_confirms(tmp_path):
    ledger=make(tmp_path)
    r=issue(ledger,times=[RECEIVED+100,RECEIVED+200,RECEIVED+199])
    assert r["status"]=="missed_clock_regression"
    assert r["confirmation"]["commit_seen_ms"]<r["observation"]["observed_ms"]


def test_parallel_duplicate_single_issuance(tmp_path):
    make(tmp_path)
    def run(_):
        return issue(make(tmp_path))
    with ThreadPoolExecutor(max_workers=5) as ex:
        replies=list(ex.map(run,range(5)))
    assert sorted(x["status"] for x in replies)==["confirmed"]+["duplicate_candle"]*4
    assert len(make(tmp_path).records())==1


def test_wrong_database_and_fixture_cohort_are_not_interchangeable(tmp_path):
    with pytest.raises(ValueError,match="dedicated"):
        obs.Issue28Ledger(tmp_path/"daily-benchmark.sqlite3")
    with pytest.raises(ValueError,match="dedicated"):
        obs.Issue28Ledger(tmp_path/obs.FIXTURE_DB)
    db=tmp_path/obs.LIVE_DB
    with sqlite3.connect(db) as c:
        c.execute("CREATE TABLE existing_state (value TEXT)")
    before=db.read_bytes()
    with pytest.raises(ValueError,match="unrecognized"):
        obs.Issue28Ledger(db)
    assert db.read_bytes()==before


def test_append_only_and_integrity_verification(tmp_path):
    ledger=make(tmp_path)
    issue(ledger)
    with sqlite3.connect(ledger.path) as db:
        with pytest.raises(sqlite3.DatabaseError,match="immutable"):
            db.execute("UPDATE observations SET body='{}'")
        with pytest.raises(sqlite3.DatabaseError,match="immutable"):
            db.execute("DELETE FROM confirmations")
        # Explicit tamper of the database outside the runner is still detected
        # by the content hash; this is local integrity, not remote attestation.
        db.execute("DROP TRIGGER observations_no_update")
        db.execute("UPDATE observations SET body='{}'")
    with pytest.raises(ValueError,match="integrity"):
        ledger.records()


def test_fixture_cannot_use_real_clock_entrypoint(tmp_path):
    ledger=make(tmp_path)
    with pytest.raises(ValueError,match="fixture"):
        ledger.observe(envelope(1000000000))
    assert ledger.records()==[]


def test_revised_duplicate_candle_refused_not_rewritten(tmp_path):
    ledger=make(tmp_path)
    old=issue(ledger)
    revised=envelope()
    revised["rows"][-2][4]="103"
    with pytest.raises(ValueError,match="conflicting"):
        issue(ledger,revised)
    assert ledger.records()==[old]


def test_before_assumed_close_availability_excludes_previous_and_current(tmp_path):
    # At boundary +500ms, a just-closed candle is still embargoed.
    ledger=make(tmp_path)
    received=BASE+500
    r=issue(ledger,envelope(received),[received+100,received+200,received+300])
    assert r["observation"]["latest_open_ms"]==BASE-2*PERIOD
    assert len(r["observation"]["closed_rows"])==98
    assert r["status"]=="no_signal"


def test_fixture_clock_rejected_on_production_ledger_without_rows(tmp_path):
    ledger=obs.Issue28Ledger(tmp_path/obs.LIVE_DB)
    with pytest.raises(ValueError,match="fixture"):
        ledger._observe_fixture(envelope(),Clock(RECEIVED))
    assert ledger.records()==[]


def test_unrelated_database_does_not_get_modified_by_observe(tmp_path):
    ledger=make(tmp_path)
    with pytest.raises(ValueError,match="wrong"):
        issue(ledger,{"symbol":"BTCUSDT"})
    with sqlite3.connect(ledger.path) as db:
        assert db.execute("SELECT COUNT(*) FROM observations").fetchone()[0]==0
        assert db.execute("SELECT COUNT(*) FROM confirmations").fetchone()[0]==0


def test_clock_rollback_before_insert_fails_closed(tmp_path):
    ledger=make(tmp_path)
    with pytest.raises(ValueError,match="regressed"):
        issue(ledger,times=[RECEIVED+200,RECEIVED+100])
    assert ledger.records()==[]


def test_real_clock_rejects_noncurrent_fixture_data(tmp_path):
    ledger=obs.Issue28Ledger(tmp_path/obs.LIVE_DB)
    with pytest.raises(ValueError,match="stale or future"):
        ledger.observe(envelope(1000000000))
    assert ledger.records()==[]


def test_cohort_cannot_mix_source_versions(monkeypatch,tmp_path):
    ledger=make(tmp_path);old=issue(ledger)
    original=obs._source_sha256
    def changed(path):
        return "f"*64 if str(path)==str(obs.__file__) else original(path)
    monkeypatch.setattr(obs,"_source_sha256",changed)
    with pytest.raises(ValueError,match="version changed"):
        issue(ledger)
    assert ledger.records()==[old]
