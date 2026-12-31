"""Offline local-state snapshot and non-destructive recovery staging.

This is not a broker reconciliation, credential backup, or release authorization.
Stop all application processes before making a multi-database snapshot.
"""
import argparse
from contextlib import closing
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import sqlite3
import time

LEGACY_DATABASES = {
    "telemetry.sqlite3": {"account_snapshots", "closed_trades", "operational_events",
        "demo_exposure_receipts", "demo_exposure_failures", "demo_valuation_receipts",
        "demo_account_risk_receipts", "demo_account_risk_integrity",
        "demo_risk_eligibility_receipts", "demo_order_check_receipts", "demo_lifecycle_events"},
    "diagnostics.sqlite3": {"diagnostic_jobs"},
}
# This versioned compatibility contract is generated from the real
# TelemetryStore, DemoLedger and TaskManager schema constructors. The
# regression drill recreates all three and checks the exact contract, so
# changes to those constructors require an explicit new schema version.
DATABASES = {
    "telemetry.sqlite3": LEGACY_DATABASES["telemetry.sqlite3"] | {
        "display_timezone_preferences", "mt5_episode_reviews",
        "paper_decisions", "paper_entries", "paper_outcomes", "paper_cycles",
        "pdca_plans", "pdca_checks", "pdca_actions",
    },
    "diagnostics.sqlite3": LEGACY_DATABASES["diagnostics.sqlite3"],
}
SCHEMA_CONTRACT = "workstation-v2"
SCHEMA_DIGESTS = {
    # DurableFixtureRiskBook adds its fixture-only journal to the same
    # canonical telemetry file. Both forms are valid, while any other schema
    # change remains rejected by the exact fingerprint check below.
    "telemetry.sqlite3": {
        "4cf7fe3929a4481a5d6ab6b9a794198e7ff0d8c2d29d558b1f05ac287705d59a",
        "529a35fc668ef40ca0ab40b42461d0f86078e2298027e25985f51a8001cf9edc",
        # Additive opt-in PDCA family registry; older v2 snapshots retain
        # their exact prior schema and counts, never synthesize missing rows.
        "e067be84cb3bc92fc89adf973cefac7b23d3cee166e40c65f92e55695a893e82",
        "0653c7655e1f4429a24de74ea7fb0f694a2ea3c9b01c96b3665834edac4efb71",
    },
    "diagnostics.sqlite3": "d87a2e9a9c9077d6b118f6413738af5870a53f068823419bcc86fe436a6ffdc6",
}
OPTIONAL_TABLES = {"telemetry.sqlite3": {"fixture_risk_events","pdca_trial_families","pdca_trial_members"}}
MANIFEST = "state-manifest.json"


def _path(value):
    p = Path(os.path.abspath(value))
    if p.resolve() != p or p.is_symlink():
        raise ValueError("redirected state path")
    return p


def _file(p):
    p = _path(p)
    if not p.is_file():
        raise ValueError(f"missing required file: {p.name}")
    return p


def _directory(p):
    p = _path(p)
    if not p.is_dir():
        raise ValueError("existing directory required")
    return p


def _new_directory(source, dest):
    dest = _path(dest)
    if (dest == source or dest.is_relative_to(source) or source.is_relative_to(dest)
            or dest.exists()):
        raise ValueError("destination must be a new, separate directory")
    _directory(dest.parent)
    dest.mkdir(mode=0o700)  # atomic no-overwrite reservation
    return dest


def _new_file(p):
    with os.fdopen(os.open(p, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "wb"):
        pass


def _sync(p):
    with p.open("r+b") as stream:
        os.fsync(stream.fileno())


def _hash(p):
    with _file(p).open("rb") as stream:
        h = sha256()
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def _inspect(p, required, *, current=False):
    # Snapshots are standalone, committed, DELETE-journal databases.
    if any(Path(str(p) + ext).exists() or Path(str(p) + ext).is_symlink()
           for ext in ("-wal", "-shm", "-journal")):
        raise ValueError("snapshot contains SQLite sidecar")
    with closing(sqlite3.connect(_file(p).as_uri() + "?mode=ro&immutable=1", uri=True)) as db:
        db.execute("PRAGMA trusted_schema=OFF")
        if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise ValueError("SQLite integrity check failed")
        if db.execute("PRAGMA foreign_key_check").fetchone() is not None:
            raise ValueError("SQLite foreign key check failed")
        schema = db.execute("SELECT name,sql FROM sqlite_schema WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name").fetchall()
        if not required.issubset({name for name, _ in schema}):
            raise ValueError("required state tables missing")
        if current:
            # Validate all named schema objects, not just an arbitrary set of
            # table names. This binds columns/types, primary/unique keys, FK
            # declarations, CHECK constraints and named indexes; extra
            # triggers/views/tables are not silently part of this contract.
            objects=db.execute("SELECT type,name,tbl_name,sql FROM sqlite_schema "
                               "WHERE name NOT GLOB 'sqlite_*' ORDER BY type,name").fetchall()
            if any(not isinstance(sql,str) for _,_,_,sql in objects):
                raise ValueError("unexpected state schema object")
            normalized=[(kind,name,table," ".join(sql.split()))
                        for kind,name,table,sql in objects]
            contract_hash=sha256(json.dumps(normalized,separators=(",",":")).encode()).hexdigest()
            allowed_digests = SCHEMA_DIGESTS[p.name]
            if isinstance(allowed_digests, str):
                allowed_digests = {allowed_digests}
            if contract_hash not in allowed_digests:
                raise ValueError("state schema contract mismatch")
            if (p.name=="telemetry.sqlite3" and "pdca_trial_families" not in {name for name,_ in schema}
                    and db.execute("SELECT 1 FROM pdca_checks WHERE json_extract(check_json,'$.schema')='pdca-check-v2' LIMIT 1").fetchone()):
                raise ValueError("state schema missing referenced PDCA family registry")
        # Only report allowlisted table counts, not any personal payloads.
        names = set(required) | (OPTIONAL_TABLES.get(p.name, set()) & {name for name, _ in schema})
        counts = {name: db.execute(f'SELECT COUNT(*) FROM "{name}"').fetchone()[0] for name in sorted(names)}
    result={"sha256": _hash(p), "size_bytes": p.stat().st_size, "table_counts": counts,
            "schema_sha256": sha256(json.dumps(schema, separators=(",", ":")).encode()).hexdigest()}
    if current:
        result["schema_contract_sha256"]=contract_hash
    return result


def _snapshot(src, dest):
    _new_file(dest)
    for ext in ("-wal", "-shm", "-journal"):
        sidecar = Path(str(src) + ext)
        if sidecar.exists() or sidecar.is_symlink():
            _file(sidecar)
    # SQLite's own backup API includes committed WAL records; copying only
    # the source main file would silently omit them.
    deadline = time.monotonic() + 30
    def progress(status, remaining, total):
        if time.monotonic() > deadline:
            raise TimeoutError("SQLite backup deadline exceeded")
    with closing(sqlite3.connect(_file(src).as_uri() + "?mode=ro", uri=True, timeout=5)) as old, \
         closing(sqlite3.connect(dest, timeout=5)) as new:
        old.backup(new, pages=256, progress=progress, sleep=0.05)
        if new.execute("PRAGMA journal_mode=DELETE").fetchone()[0] != "delete":
            raise ValueError("snapshot is not independently committed")
    _sync(dest)


def backup(source, destination, *, offline_confirmed=False):
    if offline_confirmed is not True:
        raise ValueError("stop the application and confirm offline state first")
    source = _directory(source)
    for name in DATABASES:
        _file(source / name)
    dest = _new_directory(source, destination)
    try:
        files = {}
        for name, required in DATABASES.items():
            _snapshot(source / name, dest / name)
            files[name] = _inspect(dest / name, required, current=True)
        manifest = {"version": 2, "schema_contract": SCHEMA_CONTRACT,
                    "created_at_utc": datetime.now(timezone.utc).isoformat(),
                    "offline_operator_confirmed": True, "databases": files,
                    "execution_authorized": False}
        p = dest / MANIFEST
        _new_file(p)
        p.write_text(json.dumps(manifest, sort_keys=True, indent=2), encoding="utf-8")
        _sync(p)
        return verify(dest)
    except BaseException:
        shutil.rmtree(dest)
        raise


def verify(source, *, allow_legacy=False):
    source = _directory(source)
    manifest_path = _file(source / MANIFEST)
    if manifest_path.stat().st_size > 65536:
        raise ValueError("oversized manifest")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if (not isinstance(manifest, dict) or type(manifest.get("version")) is not int or manifest["version"] not in (1, 2)
            or manifest.get("offline_operator_confirmed") is not True
            or manifest.get("execution_authorized") is not False
            or not isinstance(manifest.get("databases"), dict)
            or set(manifest["databases"]) != set(DATABASES)):
        raise ValueError("unsupported or incomplete state manifest")
    current=manifest["version"]==2
    if not current and allow_legacy is not True:
        raise ValueError("legacy v1 snapshot requires explicit legacy verification or migration")
    if current and manifest.get("schema_contract")!=SCHEMA_CONTRACT:
        raise ValueError("unsupported state schema contract")
    created = datetime.fromisoformat(manifest["created_at_utc"])
    if created.utcoffset() != timezone.utc.utcoffset(created):
        raise ValueError("invalid UTC manifest timestamp")
    if {p.name for p in source.iterdir()} != {*DATABASES, MANIFEST}:
        raise ValueError("unexpected snapshot files")
    for name, required in (DATABASES if current else LEGACY_DATABASES).items():
        if _inspect(source / name, required, current=current) != manifest["databases"][name]:
            raise ValueError("state snapshot differs from manifest")
    return manifest


def restore(source, destination, *, allow_legacy=False):
    """Stage verified state into a NEW folder; never replace active data."""
    source = _directory(source)
    manifest = verify(source,allow_legacy=allow_legacy)
    legacy=manifest["version"]==1
    dest = _new_directory(source, destination)
    try:
        for name in (*DATABASES, MANIFEST):
            p = dest / name
            _new_file(p)
            shutil.copyfile(_file(source / name), p)
            _sync(p)
        if verify(dest,allow_legacy=allow_legacy) != manifest:
            raise ValueError("staged recovery differs from verified snapshot")
        return {"manifest": manifest, "status": "legacy_staged_only" if legacy else "staged_only",
                "schema_migration_required": legacy,
                "broker_reconciliation_required": True, "execution_authorized": False}
    except BaseException:
        shutil.rmtree(dest)
        raise


def migrate_legacy(source,destination):
    """Reissue v1 metadata in a new folder only if all v2 evidence exists.

    V1 cannot distinguish an older legitimate schema from missing newer
    data. Never manufacture empty ledger tables or call app constructors
    to make an incomplete historical snapshot appear current.
    """
    source=_directory(source)
    legacy=verify(source,allow_legacy=True)
    if legacy["version"]!=1:
        raise ValueError("migration requires a legacy v1 snapshot")
    # Preflight before creating a destination, then verify the actual copy.
    for name,required in DATABASES.items():
        _inspect(source/name,required,current=True)
    dest=_new_directory(source,destination)
    try:
        files={}
        for name,required in DATABASES.items():
            p=dest/name
            _new_file(p)
            shutil.copyfile(_file(source/name),p)
            _sync(p)
            files[name]=_inspect(p,required,current=True)
            if files[name]["sha256"]!=legacy["databases"][name]["sha256"]:
                raise ValueError("legacy data changed during migration")
        manifest={"version":2,"schema_contract":SCHEMA_CONTRACT,
                  "created_at_utc":legacy["created_at_utc"],
                  "offline_operator_confirmed":True,"execution_authorized":False,
                  "databases":files}
        p=dest/MANIFEST
        _new_file(p)
        p.write_text(json.dumps(manifest,sort_keys=True,indent=2),encoding="utf-8")
        _sync(p)
        return verify(dest)
    except BaseException:
        shutil.rmtree(dest)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="action", required=True)
    b = subs.add_parser("backup"); b.add_argument("source"); b.add_argument("destination")
    b.add_argument("--offline-confirmed", action="store_true")
    r = subs.add_parser("restore"); r.add_argument("source"); r.add_argument("destination")
    r.add_argument("--allow-legacy",action="store_true",help="stage legacy only; not current-qualified")
    v = subs.add_parser("verify"); v.add_argument("source")
    v.add_argument("--allow-legacy",action="store_true",help="verify v1 file integrity only")
    u = subs.add_parser("migrate-legacy"); u.add_argument("source"); u.add_argument("destination")
    args = parser.parse_args()
    if args.action == "backup":
        result = backup(args.source, args.destination, offline_confirmed=args.offline_confirmed)
    elif args.action == "restore":
        result = restore(args.source, args.destination,allow_legacy=args.allow_legacy)
    elif args.action == "migrate-legacy":
        result = migrate_legacy(args.source,args.destination)
    else:
        result = verify(args.source,allow_legacy=args.allow_legacy)
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
