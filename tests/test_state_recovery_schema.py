"""Current schema qualification and immutable legacy migration."""
from contextlib import closing
from datetime import timezone,datetime
import json
import shutil
import sqlite3

import pytest
from ict_smc_quant.telemetry import TelemetryStore
from ict_smc_quant.demo_ledger import DemoLedger
from ict_smc_quant.task_manager import TaskManager
from test_state_recovery import m
from test_pdca_check import paired_plans,run_trade
from test_self_improvement import pipeline
from test_unified_runtime import T,STEP

PAPER_TABLES={"paper_decisions","paper_entries","paper_outcomes","paper_cycles",
              "pdca_plans","pdca_checks","pdca_actions"}
LEGACY_TABLES={"account_snapshots","closed_trades","operational_events",
        "demo_exposure_receipts","demo_exposure_failures","demo_valuation_receipts",
        "demo_account_risk_receipts","demo_account_risk_integrity",
        "demo_risk_eligibility_receipts","demo_order_check_receipts","demo_lifecycle_events"}

def source_state(tmp_path):
    source=tmp_path/"source"; source.mkdir()
    path=source/"telemetry.sqlite3"
    TelemetryStore(path); DemoLedger(path)
    TaskManager(source/"diagnostics.sqlite3").close()
    return source


def legacy_manifest(source,dest):
    """Recreate the exact v1 format (the original allowlist, not v2)."""
    dest.mkdir()
    files={}
    for name,required in (("telemetry.sqlite3",LEGACY_TABLES),("diagnostics.sqlite3",{"diagnostic_jobs"})):
        m._snapshot(source/name,dest/name)
        p=dest/name
        with closing(sqlite3.connect(p)) as db:
            schema=db.execute("SELECT name,sql FROM sqlite_schema WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name").fetchall()
            counts={name:db.execute(f'SELECT COUNT(*) FROM "{name}"').fetchone()[0] for name in sorted(required)}
        from hashlib import sha256
        files[name]={"sha256":m._hash(p),"size_bytes":p.stat().st_size,
                     "table_counts":counts,
                     "schema_sha256":sha256(json.dumps(schema,separators=(",",":")).encode()).hexdigest()}
    manifest=dict(version=1,created_at_utc=datetime.now(timezone.utc).isoformat(),
                  offline_operator_confirmed=True,execution_authorized=False,databases=files)
    (dest/m.MANIFEST).write_text(json.dumps(manifest),encoding="utf-8")
    return manifest


@pytest.mark.parametrize("table",sorted(PAPER_TABLES|{"display_timezone_preferences","mt5_episode_reviews"}))
def test_missing_current_table_rejected(tmp_path,table):
    source=source_state(tmp_path)
    with closing(sqlite3.connect(source/"telemetry.sqlite3")) as db,db:
        db.execute(f'DROP TABLE "{table}"')
    with pytest.raises(ValueError,match="tables missing"):
        m.backup(source,tmp_path/"backup",offline_confirmed=True)
    assert not (tmp_path/"backup").exists()


def test_legacy_shape_and_malformed_current_columns_rejected(tmp_path):
    source=source_state(tmp_path)
    with closing(sqlite3.connect(source/"telemetry.sqlite3")) as db,db:
        db.execute("DROP TABLE paper_entries")
        db.execute("CREATE TABLE paper_entries (receipt_id TEXT PRIMARY KEY)")
    with pytest.raises(ValueError,match="schema"):
        m.backup(source,tmp_path/"backup",offline_confirmed=True)
    assert not (tmp_path/"backup").exists()


@pytest.mark.parametrize("ddl",[
    "DROP INDEX idx_pdca_actions_plan",
    "CREATE TRIGGER unexpected AFTER INSERT ON paper_decisions BEGIN SELECT 1; END",
    "CREATE TABLE unexpected (x TEXT)",
    "ALTER TABLE pdca_actions ADD COLUMN extra TEXT",
])
def test_unrecognized_schema_cannot_qualify(tmp_path,ddl):
    source=source_state(tmp_path)
    with closing(sqlite3.connect(source/"telemetry.sqlite3")) as db,db:
        db.execute(ddl)
    with pytest.raises(ValueError,match="schema"):
        m.backup(source,tmp_path/"backup",offline_confirmed=True)
    assert not (tmp_path/"backup").exists()


def test_current_complete_receipts_survive_restore(tmp_path):
    store,base,candidate=paired_plans(tmp_path/"research")
    for plan in (base,candidate):
        run_trade(store,plan)
    check=store.check_pdca_plan(candidate["plan_id"],as_of=T+2*STEP)
    action=pipeline().observe_pdca_check(store,candidate["plan_id"],check["check_id"],actor="test")
    source=source_state(tmp_path)
    # Use real SQLite reproduction of the populated telemetry DB in the
    # configured filename, then add the existing demo tables.
    with closing(sqlite3.connect(store.path)) as old,closing(sqlite3.connect(source/"telemetry.sqlite3")) as new:
        old.backup(new)
    DemoLedger(source/"telemetry.sqlite3")
    snap=tmp_path/"snapshot";stage=tmp_path/"stage"
    manifest=m.backup(source,snap,offline_confirmed=True)
    counts=manifest["databases"]["telemetry.sqlite3"]["table_counts"]
    assert manifest["version"]==2 and manifest["schema_contract"]=="workstation-v2"
    assert PAPER_TABLES<=counts.keys()
    assert all(counts[k]>0 for k in PAPER_TABLES)
    assert m.restore(snap,stage)["status"]=="staged_only"
    restored=TelemetryStore(stage/"telemetry.sqlite3")
    assert restored.pdca_plan(candidate["plan_id"])==candidate
    assert restored.pdca_checks(candidate["plan_id"])==[check]
    assert restored.pdca_actions(candidate["plan_id"])==[action]
    assert restored.paper_performance()==store.paper_performance()
    assert restored.paper_decision_coverage()==store.paper_decision_coverage()
    assert m.verify(snap)==manifest


def test_v1_explicit_migration_only_if_complete(tmp_path):
    source=source_state(tmp_path)
    legacy=tmp_path/"legacy"; original=legacy_manifest(source,legacy)
    with pytest.raises(ValueError,match="legacy"):
        m.verify(legacy)
    assert m.verify(legacy,allow_legacy=True)==original
    assert m.restore(legacy,tmp_path/"legacy-stage",allow_legacy=True)["status"]=="legacy_staged_only"
    migrated=tmp_path/"migrated"
    result=m.migrate_legacy(legacy,migrated)
    assert result["version"]==2 and m.verify(migrated)==result
    assert m.verify(legacy,allow_legacy=True)==original
    for name in original["databases"]:
        assert m._hash(legacy/name)==m._hash(migrated/name)


def test_v1_missing_evidence_staged_but_not_promoted(tmp_path):
    source=source_state(tmp_path)
    with closing(sqlite3.connect(source/"telemetry.sqlite3")) as db,db:
        for table in sorted(PAPER_TABLES):
            db.execute(f'DROP TABLE "{table}"')
    legacy=tmp_path/"legacy"; original=legacy_manifest(source,legacy)
    result=m.restore(legacy,tmp_path/"legacy-stage",allow_legacy=True)
    assert result["schema_migration_required"] and not result["execution_authorized"]
    with pytest.raises(ValueError,match="tables missing"):
        m.migrate_legacy(legacy,tmp_path/"migrated")
    assert not (tmp_path/"migrated").exists()
    assert m.verify(legacy,allow_legacy=True)==original


def test_v2_contract_mismatch_rejected(tmp_path):
    source=source_state(tmp_path)
    snap=tmp_path/"snapshot"; manifest=m.backup(source,snap,offline_confirmed=True)
    manifest["schema_contract"]="wrong"
    (snap/m.MANIFEST).write_text(json.dumps(manifest),encoding="utf-8")
    with pytest.raises(ValueError,match="schema contract"):
        m.verify(snap)
