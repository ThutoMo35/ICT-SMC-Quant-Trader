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

DATABASES = {
    "telemetry.sqlite3": {"account_snapshots", "closed_trades", "operational_events",
        "demo_exposure_receipts", "demo_exposure_failures", "demo_valuation_receipts",
        "demo_account_risk_receipts", "demo_account_risk_integrity",
        "demo_risk_eligibility_receipts", "demo_order_check_receipts", "demo_lifecycle_events"},
    "diagnostics.sqlite3": {"diagnostic_jobs"},
}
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


def _inspect(p, required):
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
        # Only report allowlisted table counts, not any personal payloads.
        counts = {name: db.execute(f'SELECT COUNT(*) FROM "{name}"').fetchone()[0] for name in sorted(required)}
    return {"sha256": _hash(p), "size_bytes": p.stat().st_size, "table_counts": counts,
            "schema_sha256": sha256(json.dumps(schema, separators=(",", ":")).encode()).hexdigest()}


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
            files[name] = _inspect(dest / name, required)
        manifest = {"version": 1, "created_at_utc": datetime.now(timezone.utc).isoformat(),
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


def verify(source):
    source = _directory(source)
    manifest_path = _file(source / MANIFEST)
    if manifest_path.stat().st_size > 65536:
        raise ValueError("oversized manifest")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if (not isinstance(manifest, dict) or type(manifest.get("version")) is not int or manifest["version"] != 1
            or manifest.get("offline_operator_confirmed") is not True
            or manifest.get("execution_authorized") is not False
            or not isinstance(manifest.get("databases"), dict)
            or set(manifest["databases"]) != set(DATABASES)):
        raise ValueError("unsupported or incomplete state manifest")
    created = datetime.fromisoformat(manifest["created_at_utc"])
    if created.utcoffset() != timezone.utc.utcoffset(created):
        raise ValueError("invalid UTC manifest timestamp")
    if {p.name for p in source.iterdir()} != {*DATABASES, MANIFEST}:
        raise ValueError("unexpected snapshot files")
    for name, required in DATABASES.items():
        if _inspect(source / name, required) != manifest["databases"][name]:
            raise ValueError("state snapshot differs from manifest")
    return manifest


def restore(source, destination):
    """Stage verified state into a NEW folder; never replace active data."""
    source = _directory(source)
    manifest = verify(source)
    dest = _new_directory(source, destination)
    try:
        for name in (*DATABASES, MANIFEST):
            p = dest / name
            _new_file(p)
            shutil.copyfile(_file(source / name), p)
            _sync(p)
        if verify(dest) != manifest:
            raise ValueError("staged recovery differs from verified snapshot")
        return {"manifest": manifest, "status": "staged_only",
                "broker_reconciliation_required": True, "execution_authorized": False}
    except BaseException:
        shutil.rmtree(dest)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="action", required=True)
    b = subs.add_parser("backup"); b.add_argument("source"); b.add_argument("destination")
    b.add_argument("--offline-confirmed", action="store_true")
    r = subs.add_parser("restore"); r.add_argument("source"); r.add_argument("destination")
    v = subs.add_parser("verify"); v.add_argument("source")
    args = parser.parse_args()
    if args.action == "backup":
        result = backup(args.source, args.destination, offline_confirmed=args.offline_confirmed)
    elif args.action == "restore":
        result = restore(args.source, args.destination)
    else:
        result = verify(args.source)
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
