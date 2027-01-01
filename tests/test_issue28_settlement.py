"""Fixture-only proof of immutable issue28 four-bar settlement."""
import math
import sqlite3
from concurrent.futures import ThreadPoolExecutor
import pytest
from ict_smc_quant import issue28_issuance as obs
from test_issue28_issuance import BASE, PERIOD, RECEIVED, Clock, envelope, issue, make

MATURE = BASE + 5*PERIOD + 1000


def resolve(ledger, received=MATURE, data=None, clocks=None):
    return ledger._settle_fixture(data or envelope(received), Clock(*(clocks or [received+100,received+200])))


def test_confirmed_four_bar_score_exact_costs_and_reopen(tmp_path):
    ledger=make(tmp_path)
    original=issue(ledger)
    result=resolve(ledger)
    assert result["status"]=="scored"
    out=result["outcome"]
    assert out["observation_id"]==original["observation"]["receipt_id"]
    assert out["confirmation_id"]==original["confirmation"]["confirmation_id"]
    assert out["entry_open_ms"]==BASE+PERIOD and out["exit_close_ms"]==BASE+5*PERIOD-1
    assert [int(r[0]) for r in out["scored_rows"]]==[BASE+i*PERIOD for i in range(1,5)]
    assert out["entry_price"]==100. and out["exit_price"]==100.
    assert out["net_log_bps"]=={"0":0.,"6":-6.,"12":-12.}
    assert out["order_authority"] is False and out["actual_fills"]==0 and out["prospective"] is False
    records=make(tmp_path).records()
    assert records[0]["observation"]==original["observation"]
    assert records[0]["confirmation"]==original["confirmation"]
    assert records[0]["outcome"]==out and records[0]["status"]=="scored"
    assert resolve(make(tmp_path))["status"]=="no_pending_candidate"
    assert len(make(tmp_path).records())==1


@pytest.mark.parametrize("direction",["bullish","bearish"])
def test_score_uses_exact_entry_open_and_final_close(tmp_path,direction):
    # Bearish test uses actual scanner on a mirrored synthetic OHLC sequence.
    ledger=make(tmp_path)
    def transformed(received):
        e=envelope(received)
        for r in e["rows"]:
            t=int(r[0])
            if BASE+PERIOD<=t<=BASE+4*PERIOD:
                r[1:5]=["106","110","100","108"] if t==BASE+PERIOD else ["108","112","104","110"]
            if direction=="bearish":
                o,h,l,c=map(float,r[1:5])
                r[1:5]=[str(200-o),str(200-l),str(200-h),str(200-c)]
        return e
    first=issue(ledger,transformed(RECEIVED))
    assert first["observation"]["selected"]["direction"]==direction
    out=resolve(ledger,data=transformed(MATURE))["outcome"]
    sign=1 if direction=="bullish" else -1
    entry,exit=(106,110) if direction=="bullish" else (94,90)
    expected=sign*math.log(exit/entry)*10000
    assert out["entry_price"]==entry and out["exit_price"]==exit
    assert out["gross_log_bps"]==pytest.approx(expected)
    assert out["net_log_bps"]==pytest.approx({str(c):expected-c for c in (0,6,12)})


@pytest.mark.parametrize("received",[RECEIVED+PERIOD,BASE+4*PERIOD+2000,BASE+5*PERIOD+500])
def test_not_due_does_not_write_or_release(tmp_path,received):
    ledger=make(tmp_path);before=issue(ledger)
    r=resolve(ledger,received)
    assert r["status"]=="not_due"
    assert make(tmp_path).records()==[before]


def test_missing_window_is_not_backfilled(tmp_path):
    ledger=make(tmp_path);issue(ledger)
    received=BASE+102*PERIOD+2000
    r=resolve(ledger,received)
    assert r["status"]=="missed_outcome_window"
    assert r["outcome"]["net_log_bps"] is None and r["outcome"]["scored_rows"]==[]
    assert make(tmp_path).records()[0]["status"]=="missed_outcome_window"


def test_unconfirmed_crash_missed_without_score(tmp_path):
    ledger=make(tmp_path)
    it=iter([RECEIVED+100,RECEIVED+200])
    with pytest.raises(StopIteration):
        ledger._observe_fixture(envelope(),lambda:next(it))
    reopened=make(tmp_path)
    assert reopened.records()[0]["status"]=="unconfirmed"
    assert resolve(reopened,RECEIVED+2000)["status"]=="not_due"
    out=resolve(reopened,RECEIVED+PERIOD)["outcome"]
    assert out["status"]=="missed_unconfirmed"
    assert out["confirmation_id"] is None and out["net_log_bps"] is None
    assert reopened.records()[0]["confirmation"] is None


@pytest.mark.parametrize("mutator",[
    lambda e:e.update(symbol="ETHUSDT"),
    lambda e:e["rows"].__setitem__(50,e["rows"][49]),
    lambda e:e["rows"][50].__setitem__(2,"NaN"),
    lambda e:e.update(received_ms=MATURE-16000),
])
def test_malformed_or_stale_settlement_preserves_pending(tmp_path,mutator):
    ledger=make(tmp_path);before=issue(ledger)
    data=envelope(MATURE);mutator(data)
    with pytest.raises(ValueError):
        resolve(ledger,data=data)
    assert ledger.records()==[before]


def test_conflicting_overlap_refused_without_release(tmp_path):
    ledger=make(tmp_path);before=issue(ledger)
    data=envelope(MATURE)
    row=next(r for r in data["rows"] if r[0]==BASE-PERIOD)
    row[4]="103"
    with pytest.raises(ValueError,match="conflicting"):
        resolve(ledger,data=data)
    assert ledger.records()==[before]


def test_post_issuance_observation_conflict_refused(tmp_path):
    ledger=make(tmp_path);issue(ledger)
    later=RECEIVED+3*PERIOD
    issue(ledger,envelope(later),[later+100,later+200,later+300])
    data=envelope(MATURE)
    row=next(r for r in data["rows"] if r[0]==BASE+PERIOD)
    row[4]="105"
    with pytest.raises(ValueError,match="conflicting"):
        resolve(ledger,data=data)


def test_atomic_parallel_settlement_exactly_one(tmp_path):
    ledger=make(tmp_path);issue(ledger)
    with ThreadPoolExecutor(max_workers=5) as ex:
        statuses=list(ex.map(lambda _:resolve(make(tmp_path))["status"],range(5)))
    assert sorted(statuses)==["no_pending_candidate"]*4+["scored"]
    with sqlite3.connect(ledger.path) as db:
        assert db.execute("SELECT COUNT(*) FROM outcomes").fetchone()[0]==1


def test_scored_releases_overlap_for_next_signal(tmp_path):
    ledger=make(tmp_path);issue(ledger);resolve(ledger)
    received=BASE+6*PERIOD+2000
    e=envelope(received)
    # New closed candle exceeds prior highs; preserve all older rows.
    e["rows"][-2][1:5]=["100","130","99","129"]
    r=issue(ledger,e,[received+100,received+200,received+300])
    assert r["status"]=="confirmed"
    assert len(ledger.records())==2


def test_revised_scored_bar_cannot_enter_next_observation(tmp_path):
    ledger=make(tmp_path);issue(ledger);resolve(ledger)
    received=BASE+6*PERIOD+2000
    e=envelope(received)
    row=next(r for r in e["rows"] if r[0]==BASE+4*PERIOD)
    row[4]="100.5"
    with pytest.raises(ValueError,match="conflicting"):
        issue(ledger,e,[received+100,received+200,received+300])


def test_outcome_immutable_and_tamper_detected(tmp_path):
    ledger=make(tmp_path);issue(ledger);resolve(ledger)
    with sqlite3.connect(ledger.path) as db:
        with pytest.raises(sqlite3.DatabaseError,match="immutable"):
            db.execute("UPDATE outcomes SET body='{}'")
        with pytest.raises(sqlite3.DatabaseError,match="immutable"):
            db.execute("DELETE FROM outcomes")
        db.execute("DROP TRIGGER outcomes_no_update")
        db.execute("UPDATE outcomes SET body='{}'")
    with pytest.raises(ValueError,match="outcome integrity"):
        ledger.records()


def test_settlement_clock_regression_rejected(tmp_path):
    ledger=make(tmp_path);before=issue(ledger)
    with pytest.raises(ValueError,match="regressed"):
        resolve(ledger,clocks=[MATURE+200,MATURE+100])
    assert ledger.records()==[before]


def test_fixture_and_prospective_clocks_are_separate(tmp_path):
    with pytest.raises(ValueError,match="fixture"):
        make(tmp_path).settle(envelope(MATURE))
    live=obs.Issue28Ledger(tmp_path/obs.LIVE_DB)
    with pytest.raises(ValueError,match="fixture"):
        live._settle_fixture(envelope(MATURE),Clock(MATURE))
    assert live.records()==[]


def test_late_original_confirmation_cannot_override_missed_unconfirmed(tmp_path):
    ledger=make(tmp_path)
    def clock():
        yield RECEIVED+100
        yield RECEIVED+200
        # Simulate another process observing an unresolved plan after the
        # planned entry boundary while this process has not persisted its ACK.
        assert resolve(make(tmp_path), RECEIVED+PERIOD)["status"]=="missed_unconfirmed"
        yield RECEIVED+300
    times=clock()
    result=ledger._observe_fixture(envelope(),lambda:next(times))
    assert result["status"]=="missed_unconfirmed"
    assert make(tmp_path).records()[0]["confirmation"] is None


def test_missing_outcome_table_cannot_be_recreated_after_migration(tmp_path):
    ledger=make(tmp_path);issue(ledger);resolve(ledger)
    with sqlite3.connect(ledger.path) as db:
        db.execute("DROP TABLE outcomes")
    with pytest.raises(ValueError,match="damaged"):
        make(tmp_path)


def test_pre_settlement_schema_migration_preserves_observation(tmp_path):
    ledger=make(tmp_path);before=issue(ledger)
    with sqlite3.connect(ledger.path) as db:
        # Inert representation of the F84 schema before any outcome existed.
        db.execute("DROP TABLE outcomes")
        db.execute("PRAGMA user_version=0")
    restored=make(tmp_path)
    assert restored.records()==[before]
    with sqlite3.connect(restored.path) as db:
        assert db.execute("PRAGMA user_version").fetchone()[0]==1
        assert db.execute("SELECT COUNT(*) FROM outcomes").fetchone()[0]==0


def test_rehashed_but_wrong_score_cannot_release_pending(tmp_path):
    import json
    ledger=make(tmp_path);issue(ledger);resolve(ledger)
    with sqlite3.connect(ledger.path) as db:
        body=json.loads(db.execute("SELECT body FROM outcomes").fetchone()[0])
        body["net_log_bps"]["6"]=10000.
        body["outcome_id"]=obs._digest({k:v for k,v in body.items() if k!="outcome_id"})
        db.execute("DROP TRIGGER outcomes_no_update")
        db.execute("UPDATE outcomes SET body=?",(json.dumps(body),))
    with pytest.raises(ValueError,match="outcome integrity"):
        ledger.records()


def test_settlement_rejects_changed_issuance_source(monkeypatch,tmp_path):
    ledger=make(tmp_path);before=issue(ledger)
    monkeypatch.setattr(obs,"_versions",lambda:{"parser":"x","contracts":"x","issuance":"x"})
    with pytest.raises(ValueError,match="version changed"):
        resolve(ledger)
    assert ledger.records()==[before]


def test_missed_commit_cannot_be_scored_even_after_four_bars(tmp_path):
    ledger=make(tmp_path)
    original=issue(ledger,times=[RECEIVED+100,RECEIVED+200,BASE+PERIOD])
    assert original["status"]=="missed_commit_deadline"
    assert resolve(ledger)["status"]=="no_pending_candidate"
    assert ledger.records()==[original]
