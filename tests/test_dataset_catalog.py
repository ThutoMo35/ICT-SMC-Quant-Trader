import json
from datetime import datetime, timezone

from ict_smc_quant.dataset_catalog import DatasetCatalog, cross_validate_tick_quotes


def test_dataset_serials_are_unique_and_manifests_are_reproducible(tmp_path):
    now = datetime(2026, 12, 26, 8, 0, tzinfo=timezone.utc)
    with DatasetCatalog(tmp_path / "catalog.sqlite3", tmp_path / "manifests") as catalog:
        first = catalog.reserve(dataset_type="M1_BID", instrument="EURUSD",
                                source_id="dukascopy", source_sha256="a" * 64, now=now)
        second = catalog.reserve(dataset_type="M1_BID", instrument="EURUSD",
                                 source_id="dukascopy", source_sha256="b" * 64, now=now)
        assert first.dataset_serial == "DS-20261226-000001"
        assert second.dataset_serial == "DS-20261226-000002"
        receipt = catalog.commit_ingestion(
            first,
            rows=[{"timestamp": "2026-01-01T00:00:00+00:00", "close": 1.1}],
            timestamps=[datetime(2026, 1, 1, tzinfo=timezone.utc)],
            write_parquet=False,
            metadata={"bid_ask": "bid_only"},
        )
        assert receipt.status == "complete"
        assert len(receipt.receipt_sha256) == 64
        manifest = json.loads((tmp_path / "manifests" / f"{first.dataset_serial}.json").read_text())
        assert manifest["identity"]["dataset_serial"] == first.dataset_serial
        assert manifest["row_count"] == 1
        assert catalog.list_datasets()[0]["status"] == "complete"


def test_cross_validation_reports_differences_without_averaging():
    from dataclasses import dataclass
    from datetime import timedelta

    @dataclass
    class Quote:
        timestamp: datetime
        bid: float
        ask: float

    t0 = datetime(2026, 1, 1, tzinfo=timezone.utc)
    primary = [Quote(t0, 1.1, 1.2), Quote(t0 + timedelta(seconds=1), 1.11, 1.21)]
    reference = [Quote(t0, 1.1, 1.2), Quote(t0 + timedelta(seconds=1), 1.12, 1.22)]
    result = cross_validate_tick_quotes(primary, reference)
    assert result["matched_timestamps"] == 2
    assert result["price_mismatch_count"] == 1
    assert result["pass"] is False


def test_parquet_ingestion_writes_partitioned_files_and_hashes(tmp_path):
    import pytest
    pytest.importorskip("pyarrow")
    stamp = datetime(2026, 1, 1, tzinfo=timezone.utc)
    with DatasetCatalog(tmp_path / "catalog.sqlite3", tmp_path / "manifests") as catalog:
        identity = catalog.reserve(dataset_type="M1_BID", instrument="EURUSD",
                                   source_id="fixture", source_sha256="c" * 64, now=stamp)
        receipt = catalog.commit_ingestion(
            identity,
            rows=[{"timestamp": stamp.isoformat(), "open": 1.1, "high": 1.2,
                   "low": 1.0, "close": 1.15}],
            timestamps=[stamp],
            output_root=tmp_path / "parquet",
        )
        assert receipt.parquet_path is not None
        files = list((tmp_path / "parquet").rglob("*.parquet"))
        assert len(files) == 1
        manifest = json.loads((tmp_path / "manifests" / f"{identity.dataset_serial}.json").read_text())
        assert manifest["storage"]["files"][0]["sha256"]
