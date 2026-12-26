"""Dataset identity, immutable manifests, receipts and optional Parquet persistence.

No network, broker, account or order access. Each ingestion gets a unique
calendar-date serial: DS-YYYYMMDD-NNNNNN. Serial allocation is transactional.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import date, datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import sqlite3
from typing import Iterable, Mapping, Sequence


def sha256_file(path: str | Path, *, chunk_size: int = 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(chunk_size), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _json_default(value: object) -> str:
    if isinstance(value, datetime):
        if value.tzinfo is None or value.utcoffset() is None or value.utcoffset().total_seconds() != 0:
            raise ValueError("manifest timestamps must be timezone-aware UTC")
        return value.astimezone(timezone.utc).isoformat()
    raise TypeError(f"unsupported manifest value: {type(value).__name__}")


@dataclass(frozen=True, slots=True)
class DatasetIdentity:
    dataset_serial: str
    dataset_id: str
    dataset_type: str
    instrument: str
    source_id: str
    source_sha256: str
    created_at_utc: str


@dataclass(frozen=True, slots=True)
class IngestionReceipt:
    dataset_serial: str
    dataset_id: str
    status: str
    row_count: int
    coverage_start_utc: str | None
    coverage_end_utc: str | None
    missing_interval_count: int
    source_sha256: str
    manifest_path: str
    parquet_path: str | None
    receipt_sha256: str


class DatasetCatalog:
    """SQLite-backed monotonic serial allocator and manifest/receipt writer."""

    def __init__(self, database: str | Path = "data/catalog/datasets.sqlite3",
                 manifest_dir: str | Path = "data/manifests") -> None:
        self.database = Path(database)
        self.manifest_dir = Path(manifest_dir)
        self.database.parent.mkdir(parents=True, exist_ok=True)
        self.manifest_dir.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(self.database, timeout=30)
        self.connection.row_factory = sqlite3.Row
        self.connection.execute("PRAGMA journal_mode=WAL")
        self.connection.execute("PRAGMA foreign_keys=ON")
        self.connection.executescript("""
            CREATE TABLE IF NOT EXISTS dataset_serials (
                serial_date TEXT PRIMARY KEY,
                last_value INTEGER NOT NULL CHECK(last_value >= 0)
            );
            CREATE TABLE IF NOT EXISTS datasets (
                dataset_serial TEXT PRIMARY KEY,
                dataset_id TEXT NOT NULL UNIQUE,
                dataset_type TEXT NOT NULL,
                instrument TEXT NOT NULL,
                source_id TEXT NOT NULL,
                source_sha256 TEXT NOT NULL,
                created_at_utc TEXT NOT NULL,
                status TEXT NOT NULL,
                manifest_path TEXT,
                receipt_sha256 TEXT
            );
        """)
        self.connection.commit()

    def close(self) -> None:
        self.connection.close()

    def __enter__(self) -> "DatasetCatalog":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def reserve(self, *, dataset_type: str, instrument: str, source_id: str,
                source_sha256: str, now: datetime | None = None) -> DatasetIdentity:
        if not all(x.strip() for x in (dataset_type, instrument, source_id)):
            raise ValueError("dataset_type, instrument and source_id are required")
        if len(source_sha256) != 64:
            raise ValueError("source_sha256 must be a SHA-256 hex digest")
        stamp = now or datetime.now(timezone.utc)
        if stamp.tzinfo is None or stamp.utcoffset() is None or stamp.utcoffset().total_seconds() != 0:
            raise ValueError("now must be timezone-aware UTC")
        day = stamp.date().strftime("%Y%m%d")
        with self.connection:
            self.connection.execute(
                "INSERT OR IGNORE INTO dataset_serials(serial_date,last_value) VALUES (?,0)", (day,)
            )
            self.connection.execute(
                "UPDATE dataset_serials SET last_value=last_value+1 WHERE serial_date=?", (day,)
            )
            number = self.connection.execute(
                "SELECT last_value FROM dataset_serials WHERE serial_date=?", (day,)
            ).fetchone()[0]
            serial = f"DS-{day}-{number:06d}"
            dataset_id = f"{serial}-{instrument.upper().replace('/', '_')}-{dataset_type.upper()}"
            created = stamp.astimezone(timezone.utc).isoformat()
            self.connection.execute(
                """INSERT INTO datasets(dataset_serial,dataset_id,dataset_type,instrument,
                   source_id,source_sha256,created_at_utc,status)
                   VALUES(?,?,?,?,?,?,?,'reserved')""",
                (serial, dataset_id, dataset_type, instrument, source_id, source_sha256, created),
            )
        return DatasetIdentity(serial, dataset_id, dataset_type, instrument, source_id,
                               source_sha256, created)

    def commit_ingestion(
        self,
        identity: DatasetIdentity,
        *,
        rows: Sequence[Mapping[str, object]],
        timestamps: Sequence[datetime],
        missing_interval_count: int = 0,
        output_root: str | Path = "data/parquet",
        write_parquet: bool = True,
        metadata: Mapping[str, object] | None = None,
    ) -> IngestionReceipt:
        if len(rows) != len(timestamps):
            raise ValueError("rows and timestamps must have equal lengths")
        if missing_interval_count < 0:
            raise ValueError("missing_interval_count cannot be negative")
        if any(t.tzinfo is None or t.utcoffset() is None or t.utcoffset().total_seconds() != 0 for t in timestamps):
            raise ValueError("coverage timestamps must be timezone-aware UTC")
        parquet_path: str | None = None
        parquet_files: list[dict[str, object]] = []
        if write_parquet:
            try:
                import pyarrow as pa
                import pyarrow.dataset as ds
            except ImportError as exc:
                raise RuntimeError("Parquet persistence requires optional dependency: pip install -e '.[parquet]'") from exc
            if rows:
                enriched = []
                for row, stamp in zip(rows, timestamps):
                    item = dict(row)
                    item["dataset_serial"] = identity.dataset_serial
                    item["dataset_id"] = identity.dataset_id
                    item["instrument"] = identity.instrument
                    item["year"] = stamp.year
                    item["month"] = stamp.month
                    enriched.append(item)
                table = pa.Table.from_pylist(enriched)
                root = Path(output_root) / f"dataset_serial={identity.dataset_serial}"
                root.mkdir(parents=True, exist_ok=False)
                ds.write_dataset(
                    table, base_dir=str(root), format="parquet",
                    partitioning=ds.partitioning(
                        pa.schema([pa.field("instrument", pa.string()),
                                   pa.field("year", pa.int64()),
                                   pa.field("month", pa.int64())]),
                        flavor="hive",
                    ),
                    basename_template="part-{i}.parquet",
                    existing_data_behavior="error",
                )
                parquet_path = str(root)
                parquet_files = [
                    {"path": str(file), "sha256": sha256_file(file), "size_bytes": file.stat().st_size}
                    for file in sorted(root.rglob("*.parquet"))
                ]

        manifest = {
            "manifest_version": "1.0.0",
            "identity": asdict(identity),
            "schema": sorted({key for row in rows for key in row}),
            "row_count": len(rows),
            "coverage": {
                "start_utc": min(timestamps).isoformat() if timestamps else None,
                "end_utc": max(timestamps).isoformat() if timestamps else None,
                "missing_interval_count": missing_interval_count,
            },
            "storage": {"format": "parquet" if write_parquet else "metadata_only",
                        "path": parquet_path, "files": parquet_files},
            "metadata": dict(metadata or {}),
        }
        manifest_bytes = json.dumps(manifest, sort_keys=True, separators=(",", ":"),
                                     default=_json_default).encode("utf-8")
        manifest_hash = hashlib.sha256(manifest_bytes).hexdigest()
        manifest_path = self.manifest_dir / f"{identity.dataset_serial}.json"
        if manifest_path.exists():
            raise FileExistsError(f"immutable manifest already exists: {manifest_path}")
        temporary = manifest_path.with_suffix(".json.tmp")
        temporary.write_bytes(manifest_bytes)
        os.replace(temporary, manifest_path)
        receipt_payload = {
            "dataset_serial": identity.dataset_serial,
            "dataset_id": identity.dataset_id,
            "status": "complete",
            "row_count": len(rows),
            "coverage_start_utc": manifest["coverage"]["start_utc"],
            "coverage_end_utc": manifest["coverage"]["end_utc"],
            "missing_interval_count": missing_interval_count,
            "source_sha256": identity.source_sha256,
            "manifest_path": str(manifest_path),
            "parquet_path": parquet_path,
            "manifest_sha256": manifest_hash,
            "parquet_files": parquet_files,
        }
        receipt_hash = hashlib.sha256(json.dumps(
            receipt_payload, sort_keys=True, separators=(",", ":")
        ).encode()).hexdigest()
        with self.connection:
            changed = self.connection.execute(
                """UPDATE datasets SET status='complete',manifest_path=?,receipt_sha256=?
                   WHERE dataset_serial=? AND status='reserved'""",
                (str(manifest_path), receipt_hash, identity.dataset_serial),
            ).rowcount
            if changed != 1:
                raise ValueError("dataset serial is unknown or already finalized")
        return IngestionReceipt(
            identity.dataset_serial, identity.dataset_id, "complete", len(rows),
            receipt_payload["coverage_start_utc"], receipt_payload["coverage_end_utc"],
            missing_interval_count, identity.source_sha256, str(manifest_path),
            parquet_path, receipt_hash,
        )

    def list_datasets(self) -> tuple[dict[str, object], ...]:
        return tuple(dict(row) for row in self.connection.execute(
            "SELECT * FROM datasets ORDER BY dataset_serial"
        ).fetchall())


def cross_validate_tick_quotes(primary: Iterable[object], reference: Iterable[object],
                               *, price_tolerance: float = 0.0) -> dict[str, object]:
    """Compare two normalized tick streams without averaging or overwriting.

    Quote objects must expose timestamp, bid and ask. Matching is exact by UTC
    timestamp; differences remain explicit in the returned audit summary.
    """
    if price_tolerance < 0:
        raise ValueError("price_tolerance cannot be negative")
    left = {(x.timestamp, x.bid, x.ask) for x in primary}
    right = {(x.timestamp, x.bid, x.ask) for x in reference}
    left_times = {x[0] for x in left}
    right_times = {x[0] for x in right}
    common = left_times & right_times
    lmap = {x[0]: (x[1], x[2]) for x in left}
    rmap = {x[0]: (x[1], x[2]) for x in right}
    mismatches = [
        stamp.isoformat() for stamp in sorted(common)
        if abs(lmap[stamp][0] - rmap[stamp][0]) > price_tolerance
        or abs(lmap[stamp][1] - rmap[stamp][1]) > price_tolerance
    ]
    return {
        "primary_rows": len(left), "reference_rows": len(right),
        "matched_timestamps": len(common),
        "primary_only_timestamps": len(left_times - right_times),
        "reference_only_timestamps": len(right_times - left_times),
        "price_mismatch_count": len(mismatches),
        "price_mismatch_examples": mismatches[:20],
        "price_tolerance": price_tolerance,
        "pass": not mismatches and left_times == right_times,
    }
