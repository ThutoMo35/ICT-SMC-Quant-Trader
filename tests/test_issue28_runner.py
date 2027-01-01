"""Entry-point contract; all issuance and settlement use inert fixture cohorts."""
import json
from pathlib import Path
import sqlite3

import pytest

from ict_smc_quant import issue28_issuance as obs
from test_issue28_issuance import BASE, PERIOD, RECEIVED, Clock, envelope, issue, make
from test_issue28_settlement import MATURE, resolve


def runner():
    from ict_smc_quant import issue28_runner
    return issue28_runner


def write_envelope(tmp_path, value=None):
    p = tmp_path / "candles.json"
    p.write_text(json.dumps(value if value is not None else envelope()), encoding="utf-8")
    return p


def invoke(capsys, *argv):
    code = runner().main(list(map(str, argv)))
    return code, json.loads(capsys.readouterr().out)


def test_validate_input_no_scan_no_ledger(tmp_path, capsys, monkeypatch):
    p = write_envelope(tmp_path)
    monkeypatch.setattr(obs, "_clock_ms", lambda: RECEIVED+100)
    monkeypatch.setattr(obs.scanner, "scan_bars", lambda *a: pytest.fail("dry-run scanned"))
    code, result = invoke(capsys, "validate-input", "--input", p)
    assert code == 0 and result["status"] == "input_valid"
    assert result["closed_rows"] == 99
    assert result["latest_open_ms"] == BASE-PERIOD
    assert result["provider_receipt_attested"] is False
    assert result["order_authority"] is False and result["actual_fills"] == 0
    assert list(tmp_path.iterdir()) == [p]


@pytest.mark.parametrize("mutator", [
    lambda x:x.update(symbol="ETHUSDT"),
    lambda x:x.update(venue="BINANCE_SPOT"),
    lambda x:x.update(received_ms=RECEIVED+1000),
    lambda x:x.update(received_ms=RECEIVED-20000),
    lambda x:x["rows"].pop(),
    lambda x:x["rows"][-1].__setitem__(0,BASE+PERIOD),
    lambda x:x["rows"][1].__setitem__(2,"NaN"),
])
def test_bad_input_no_production_db(tmp_path,capsys,monkeypatch,mutator):
    e=envelope();mutator(e)
    path=write_envelope(tmp_path,e)
    monkeypatch.setattr(obs,"_clock_ms",lambda:RECEIVED+100)
    code,result=invoke(capsys,"cycle","--input",path,"--state-dir",tmp_path)
    assert code!=0 and result["status"]=="rejected"
    assert result["stage"]=="input" and result["order_authority"] is False
    assert not (tmp_path/obs.LIVE_DB).exists()


@pytest.mark.parametrize("content", [
    b'{"symbol":"BTCUSDT","symbol":"OTHER"}',
    b'{"rows": NaN}',
    b'{"rows": Infinity}',
    b'\xff',
    b'['*3000+b']'*3000,
    b' '*300000,
])
def test_strict_bounded_json_rejected(tmp_path,capsys,content):
    path=tmp_path/"candles.json";path.write_bytes(content)
    code,result=invoke(capsys,"validate-input","--input",path)
    assert code!=0 and result["status"]=="rejected"
    assert str(path) not in json.dumps(result)


def test_missing_input_directory_and_bad_cli(tmp_path,capsys):
    for path in (tmp_path/"missing",tmp_path):
        code,result=invoke(capsys,"validate-input","--input",path)
        assert code!=0 and result["status"]=="rejected"
    code,result=invoke(capsys,"validate-input","--input", "sensitive-text","--unsupported")
    assert code!=0 and "sensitive-text" not in json.dumps(result)


def test_symlink_input_rejected(tmp_path,capsys):
    p=write_envelope(tmp_path); alias=tmp_path/"alias.json"
    try:alias.symlink_to(p)
    except (OSError,NotImplementedError):pytest.skip("symlinks unavailable")
    code,result=invoke(capsys,"validate-input","--input",alias)
    assert code!=0 and result["status"]=="rejected"


def test_missing_report_does_not_create_db(tmp_path,capsys):
    code,result=invoke(capsys,"report","--state-dir",tmp_path)
    assert code!=0 and result["stage"]=="report"
    assert list(tmp_path.iterdir())==[]


def test_read_only_open_preserves_fixture_db_and_reports_scores(tmp_path):
    ledger=make(tmp_path);issue(ledger);resolve(ledger)
    before=ledger.path.read_bytes();mtime=ledger.path.stat().st_mtime_ns
    readonly=obs.Issue28Ledger(ledger.path,fixture=True,read_only=True)
    summary=runner().report(readonly)
    assert summary["prospective"] is False
    assert summary["cohort"]==obs.FIXTURE_COHORT
    assert summary["observation_count"]==1 and summary["scored_count"]==1
    assert summary["confirmed_count"]==1 and summary["pending_count"]==0
    assert summary["cost_metrics"]["0"]=={"mean_net_log_bps":0.0,"positive_rate":0.0}
    assert summary["cost_metrics"]["6"]=={"mean_net_log_bps":-6.0,"positive_rate":0.0}
    assert summary["actual_fills"]==0
    assert ledger.path.read_bytes()==before and ledger.path.stat().st_mtime_ns==mtime
    with pytest.raises(ValueError,match="read.only"):
        readonly._observe_fixture(envelope(),Clock(RECEIVED+100))


def test_read_only_open_does_not_create_or_migrate(tmp_path):
    missing=tmp_path/obs.FIXTURE_DB
    with pytest.raises((ValueError,OSError,sqlite3.Error)):
        obs.Issue28Ledger(missing,fixture=True,read_only=True)
    assert not missing.exists()
    ledger=make(tmp_path)
    with sqlite3.connect(ledger.path) as db:
        db.execute("DROP TABLE outcomes");db.execute("PRAGMA user_version=0")
    before=ledger.path.read_bytes()
    with pytest.raises(ValueError):
        obs.Issue28Ledger(ledger.path,fixture=True,read_only=True)
    assert ledger.path.read_bytes()==before


def test_empty_and_pending_metrics_are_undefined(tmp_path):
    ledger=make(tmp_path)
    empty=runner().report(ledger)
    assert empty["observation_count"]==0 and empty["scored_count"]==0
    assert empty["cost_metrics"]=={str(c):{"mean_net_log_bps":None,"positive_rate":None} for c in (0,6,12)}
    issue(ledger)
    pending=runner().report(ledger)
    assert pending["confirmed_count"]==1 and pending["pending_count"]==1
    assert pending["cost_metrics"]==empty["cost_metrics"]


class FixtureAdapter:
    """No production clock or production cohort, even in CLI orchestration tests."""
    def __init__(self,ledger,received):
        self.ledger=ledger;self.received=received
        self.cohort=ledger.cohort;self.fixture=True
    def settle(self,e):
        return self.ledger._settle_fixture(e,Clock(self.received+100,self.received+200))
    def observe(self,e):
        return self.ledger._observe_fixture(e,Clock(self.received+300,self.received+400,self.received+500))
    def records(self):
        return self.ledger.records()


def test_cycle_settles_before_observe_and_duplicate(tmp_path):
    ledger=make(tmp_path)
    first=runner().cycle(FixtureAdapter(ledger,RECEIVED),envelope())
    assert first["settlement"]["status"]=="no_pending_candidate"
    assert first["observation"]["status"]=="confirmed"
    dup=runner().cycle(FixtureAdapter(ledger,RECEIVED+600),envelope())
    assert dup["observation"]["status"]=="duplicate_candle"
    assert dup["duplicate_candle"] is True
    latter=envelope(MATURE);latter["rows"][-2][1:5]=["100","130","99","129"]
    # Latest closed bar is the final settlement bar, so it may trigger anew
    # only because the old position has already resolved.
    second=runner().cycle(FixtureAdapter(ledger,MATURE),latter)
    assert second["settlement"]["status"]=="scored"
    assert second["observation"]["status"]=="confirmed"
    summary=runner().report(ledger)
    assert summary["scored_count"]==1 and summary["pending_count"]==1


def test_settlement_error_prevents_new_observation(tmp_path):
    ledger=make(tmp_path);before=issue(ledger)
    bad=envelope(MATURE);next(r for r in bad["rows"] if r[0]==BASE-PERIOD)[4]="103"
    result=runner().cycle(FixtureAdapter(ledger,MATURE),bad)
    assert result["status"]=="rejected" and result["stage"]=="settlement"
    assert result["observation"] is None
    assert ledger.records()==[before]


@pytest.mark.parametrize("exc",[ValueError("private-key-body"),KeyboardInterrupt()])
def test_observation_error_preserves_settlement_and_sanitizes(tmp_path,exc):
    ledger=make(tmp_path);issue(ledger)
    adapter=FixtureAdapter(ledger,MATURE)
    def reject(_):raise exc
    adapter.observe=reject
    result=runner().cycle(adapter,envelope(MATURE))
    assert result["status"] in ("rejected","interrupted")
    assert result["stage"]=="observation" and result["settlement"]["status"]=="scored"
    assert "private-key-body" not in json.dumps(result)
    assert ledger.records()[0]["status"]=="scored"


def test_report_excludes_missed_and_abstentions(tmp_path):
    ledger=make(tmp_path);issue(ledger)
    resolve(ledger,BASE+102*PERIOD+2000)
    later=BASE+103*PERIOD+2000
    issue(ledger,envelope(later),[later+100,later+200,later+300])
    summary=runner().report(ledger)
    assert summary["missed_count"]==1 and summary["scored_count"]==0
    assert summary["status_counts"]["no_signal"]==1
    assert summary["cost_metrics"]["12"]["positive_rate"] is None


def test_cli_cycle_and_report_no_production_observation(tmp_path,capsys,monkeypatch):
    real=make(tmp_path);path=write_envelope(tmp_path)
    monkeypatch.setattr(obs,"_clock_ms",lambda:RECEIVED+100)
    def factory(path,**kw):
        assert Path(path).name==obs.LIVE_DB
        return FixtureAdapter(real,RECEIVED)
    monkeypatch.setattr(obs,"Issue28Ledger",factory)
    code,result=invoke(capsys,"cycle","--input",path,"--state-dir",tmp_path)
    assert code==0 and result["observation"]["status"]=="confirmed"
    assert result["prospective"] is False
    assert not (tmp_path/obs.LIVE_DB).exists()


@pytest.mark.parametrize("status,authority",[("unavailable",False),("no_pending_candidate",True)])
def test_unexpected_settlement_result_cannot_continue(tmp_path,status,authority):
    adapter=FixtureAdapter(make(tmp_path),RECEIVED)
    adapter.settle=lambda e:{"status":status,"order_authority":authority}
    adapter.observe=lambda e:pytest.fail("invalid settlement continued")
    result=runner().cycle(adapter,envelope())
    assert result["status"]=="rejected" and result["stage"]=="settlement"
    assert result["observation"] is None


def test_report_rejects_unrelated_database_without_writing(tmp_path,capsys):
    p=tmp_path/obs.LIVE_DB
    with sqlite3.connect(p) as db:
        db.execute("CREATE TABLE unrelated (x)")
    before=p.read_bytes()
    code,result=invoke(capsys,"report","--state-dir",tmp_path)
    assert code!=0 and result["status"]=="rejected"
    assert p.read_bytes()==before


def test_read_only_report_rejects_damaged_receipt(tmp_path):
    ledger=make(tmp_path);issue(ledger);resolve(ledger)
    with sqlite3.connect(ledger.path) as db:
        db.execute("DROP TRIGGER outcomes_no_update")
        db.execute("UPDATE outcomes SET body='{}'")
        db.execute("CREATE TRIGGER outcomes_no_update BEFORE UPDATE ON outcomes BEGIN SELECT RAISE(ABORT,'immutable'); END")
    before=ledger.path.read_bytes()
    readonly=obs.Issue28Ledger(ledger.path,fixture=True,read_only=True)
    with pytest.raises(ValueError,match="integrity"):
        runner().report(readonly)
    assert ledger.path.read_bytes()==before


def test_state_directory_symlink_rejected(tmp_path,capsys,monkeypatch):
    path=write_envelope(tmp_path);target=tmp_path/"target";target.mkdir()
    alias=tmp_path/"alias"
    try:alias.symlink_to(target,target_is_directory=True)
    except (OSError,NotImplementedError):pytest.skip("symlinks unavailable")
    monkeypatch.setattr(obs,"_clock_ms",lambda:RECEIVED+100)
    code,result=invoke(capsys,"cycle","--input",path,"--state-dir",alias)
    assert code!=0 and result["stage"]=="ledger"
    assert list(target.iterdir())==[]


def test_report_positive_rate_and_net_return_for_confirmed_outcome(tmp_path):
    ledger=make(tmp_path);issue(ledger)
    data=envelope(MATURE)
    data["rows"][-2][1:5]=["100","130","99","120"]
    scored=resolve(ledger,data=data)["outcome"]
    summary=runner().report(ledger)
    for cost in (0,6,12):
        assert summary["cost_metrics"][str(cost)]["mean_net_log_bps"]==pytest.approx(scored["net_log_bps"][str(cost)])
        assert summary["cost_metrics"][str(cost)]["positive_rate"]==1.0
    assert summary["account_pnl"] is None and summary["actual_fills"]==0
