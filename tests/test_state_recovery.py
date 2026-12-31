import importlib.util
import json
from datetime import timedelta
from contextlib import closing
from pathlib import Path
import sqlite3

import pytest
from ict_smc_quant.demo_ledger import DemoLedger
from ict_smc_quant.durable_risk import DurableFixtureRiskBook
from ict_smc_quant.task_manager import TaskManager
from ict_smc_quant.telemetry import TelemetryStore
from test_demo_ledger import receipt, NOW, append

spec = importlib.util.spec_from_file_location("state_recovery", Path(__file__).resolve().parents[1] / "scripts" / "state_recovery.py")
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


@pytest.fixture
def populated(tmp_path):
    source = tmp_path / "source"; source.mkdir()
    p = source / "telemetry.sqlite3"
    store = TelemetryStore(p)
    assert store.record_operational_event(source="fixture", component="test", event_type="drill", severity="warning", detail="sample", event_key="fixture-event")
    ledger = DemoLedger(p)
    observed = receipt(); receipt_id = ledger.record(observed)
    for seq, state in enumerate(("prepared", "checking", "check_passed", "submission_started", "submission_unknown")):
        append(ledger, state, seq, {"requested_volume": .01} if seq == 0 else {})
    job = TaskManager(source / "diagnostics.sqlite3")
    completed = job.start("synthetic_execution"); job.close()
    interrupted = {"id":"interrupted", "kind":"synthetic_execution", "state":"running", "created_at":"2026-12-30T00:00:00+00:00"}
    with closing(sqlite3.connect(source / "diagnostics.sqlite3")) as db, db:
        db.execute("INSERT INTO diagnostic_jobs VALUES(?,?,?)",(interrupted["id"],interrupted["created_at"],json.dumps(interrupted)))
    return source, observed, receipt_id, completed["id"]


def test_recovery_preserves_ledger_and_fails_closed(populated, tmp_path):
    source, observed, receipt_id, completed = populated
    snap = tmp_path / "snapshot"; stage = tmp_path / "stage"
    manifest = m.backup(source,snap,offline_confirmed=True)
    assert manifest == m.verify(snap)
    assert manifest["databases"]["telemetry.sqlite3"]["table_counts"]["demo_lifecycle_events"] == 5
    assert manifest["databases"]["diagnostics.sqlite3"]["table_counts"]["diagnostic_jobs"] == 2
    result = m.restore(snap,stage)
    assert result["broker_reconciliation_required"] and not result["execution_authorized"]
    assert TelemetryStore(stage / "telemetry.sqlite3").summary()["operational_events"] == 1
    ledger = DemoLedger(stage / "telemetry.sqlite3")
    state = ledger.status(observed["account_id"],now=NOW+timedelta(seconds=35))
    assert state["receipt_id"] == receipt_id and not state["fresh"]
    assert not state["broker_risk_ledger_reconciled"]
    assert ledger.fixture_state("fixture-account","intent-1")["state"] == "submission_unknown"
    with pytest.raises(ValueError, match="illegal"):
        append(ledger,"submission_started",5)
    with pytest.raises(ValueError, match="reconciliation"):
        append(ledger,"broker_accepted",5)
    manager = TaskManager(stage / "diagnostics.sqlite3")
    try:
        rows = {j["id"]: j for j in manager.status()}
        assert rows[completed]["state"] == "completed"
        assert rows["interrupted"]["state"] == "failed"
        assert "restart" in rows["interrupted"]["error"]
    finally:
        manager.close()
    # Source and backup retain original evidence, not staged mutations.
    assert m.verify(snap) == manifest
    with closing(sqlite3.connect(source / "diagnostics.sqlite3")) as db:
        assert json.loads(db.execute("SELECT payload FROM diagnostic_jobs WHERE id='interrupted'").fetchone()[0])["state"] == "running"


def test_sqlite_backup_includes_uncheckpointed_wal(populated,tmp_path):
    source, *_ = populated
    p = source / "telemetry.sqlite3"
    # Deliberately test WAL semantics even though normal operator backup is offline.
    with closing(sqlite3.connect(p)) as writer:
        writer.execute("PRAGMA journal_mode=WAL")
        writer.execute("PRAGMA wal_autocheckpoint=0")
        assert TelemetryStore(p).record_operational_event(source="fixture",component="test",event_type="wal",severity="warning",detail="sample",event_key="wal-event")
        assert Path(str(p)+"-wal").stat().st_size > 0
        snapshot = tmp_path / "wal-snapshot"
        report = m.backup(source,snapshot,offline_confirmed=True)
        assert report["databases"][p.name]["table_counts"]["operational_events"] == 2
        assert not Path(str(snapshot / p.name)+"-wal").exists()


def test_no_overwrite_or_missing_file(populated,tmp_path):
    source,*_ = populated
    with pytest.raises(ValueError,match="confirm"):
        m.backup(source,tmp_path/"no")
    exists = tmp_path/"existing"; exists.mkdir(); (exists/"sentinel").write_text("keep")
    for dest in (exists,source,source/"nested"):
        with pytest.raises(ValueError,match="new, separate"):
            m.backup(source,dest,offline_confirmed=True)
    snap=tmp_path/"backup"; m.backup(source,snap,offline_confirmed=True)
    with pytest.raises(ValueError,match="new, separate"):
        m.restore(snap,exists)
    assert (exists/"sentinel").read_text()=="keep"
    (source/"diagnostics.sqlite3").unlink()
    with pytest.raises(ValueError,match="missing"):
        m.backup(source,tmp_path/"incomplete",offline_confirmed=True)
    assert not (tmp_path/"incomplete").exists()


def test_corruption_and_manifest_disagreement_rejected(populated,tmp_path):
    source,*_ = populated
    snap=tmp_path/"backup"; m.backup(source,snap,offline_confirmed=True)
    with closing(sqlite3.connect(snap/"diagnostics.sqlite3")) as db, db:
        db.execute("DELETE FROM diagnostic_jobs")
    with pytest.raises(ValueError,match="manifest"):
        m.restore(snap,tmp_path/"stage")
    assert not (tmp_path/"stage").exists()
    (snap/"telemetry.sqlite3").write_bytes(b"corrupt")
    with pytest.raises((sqlite3.DatabaseError,ValueError)):
        m.verify(snap)


def test_symlink_and_schema_rejected(populated,tmp_path):
    source,*_ = populated
    symlink=tmp_path/"link"
    try: symlink.symlink_to(source,target_is_directory=True)
    except (OSError, NotImplementedError): pytest.skip("symlink unavailable")
    with pytest.raises(ValueError,match="redirected"):
        m.backup(symlink,tmp_path/"no",offline_confirmed=True)
    with closing(sqlite3.connect(source/"diagnostics.sqlite3")) as db, db:
        db.execute("DROP TABLE diagnostic_jobs")
    with pytest.raises(ValueError,match="tables missing"):
        m.backup(source,tmp_path/"no",offline_confirmed=True)
    assert not (tmp_path/"no").exists()


def test_current_demo_check_receipt_survives_staged_restore(tmp_path):
    from test_demo_order_check import CheckAPI,ready,evaluate,NOW as CHECK_NOW
    source=tmp_path/"check-state";source.mkdir()
    path=source/"telemetry.sqlite3";TelemetryStore(path)
    api=CheckAPI();ledger,v,d,ob=ready(path,api)
    check=ledger.record_order_check(evaluate(api,v,d,ob))
    tasks=TaskManager(source/"diagnostics.sqlite3");tasks.close()
    snap=tmp_path/"check-backup";stage=tmp_path/"check-restored"
    manifest=m.backup(source,snap,offline_confirmed=True)
    assert manifest["databases"]["telemetry.sqlite3"]["table_counts"]["demo_order_check_receipts"]==1
    m.restore(snap,stage)
    historical=DemoLedger(stage/"telemetry.sqlite3").order_check_status(v["account_id"],now=CHECK_NOW+timedelta(seconds=6))
    assert historical["order_check_receipt_id"]==check["order_check_receipt_id"]
    assert not historical["fresh"] and not historical["execution_authorized"]
    assert not historical["order_submitted"]


def test_durable_fixture_risk_journal_survives_staged_restore(tmp_path):
    source = tmp_path / "risk-state"; source.mkdir()
    path = source / "telemetry.sqlite3"
    TelemetryStore(path)
    DurableFixtureRiskBook(path)
    tasks = TaskManager(source / "diagnostics.sqlite3"); tasks.close()

    snapshot = tmp_path / "risk-backup"
    stage = tmp_path / "risk-restored"
    manifest = m.backup(source, snapshot, offline_confirmed=True)
    assert manifest["databases"]["telemetry.sqlite3"]["table_counts"]["fixture_risk_events"] == 0
    m.restore(snapshot, stage)
    with closing(sqlite3.connect(stage / "telemetry.sqlite3")) as db:
        assert db.execute("SELECT COUNT(*) FROM fixture_risk_events").fetchone()[0] == 0
        assert m.verify(stage) == manifest
