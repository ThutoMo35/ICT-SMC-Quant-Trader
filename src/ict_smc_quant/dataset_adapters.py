"""Adapters from validated historical datasets into research contracts."""
from __future__ import annotations

from dataclasses import asdict
from datetime import timedelta
from typing import Iterable

from .contracts import MarketBar
from .m1_data import M1BidDataset


def m1_bid_to_market_bars(
    dataset: M1BidDataset,
    *,
    venue: str,
    dataset_serial: str,
    availability_delay: timedelta = timedelta(0),
) -> tuple[MarketBar, ...]:
    """Convert M1 Bid bars to closed research bars with explicit dataset lineage.

    Input timestamps are treated as bar-open timestamps. The research event
    timestamp is bar close (open + 1 minute); received_at is close plus the
    supplied delay. This is an availability assumption, not observed historical
    receipt telemetry. Use real receipt timestamps when they are available.
    """
    if not dataset_serial.strip() or not venue.strip():
        raise ValueError("dataset_serial and venue are required")
    if availability_delay < timedelta(0):
        raise ValueError("availability_delay cannot be negative")
    result = []
    for bar in dataset.bars:
        closed_at = bar.timestamp + timedelta(minutes=1)
        result.append(MarketBar(
            instrument=bar.instrument,
            venue=venue,
            timeframe="M1",
            timestamp=closed_at,
            received_at=closed_at + availability_delay,
            open=bar.open,
            high=bar.high,
            low=bar.low,
            close=bar.close,
            volume=bar.volume or 0.0,
            volume_type="unknown",
            is_closed=True,
            source_id=f"{bar.source_id}:{dataset_serial}",
        ))
    return tuple(result)


def persist_m1_bid_dataset(dataset: M1BidDataset, catalog, *,
                           write_parquet: bool = True,
                           output_root: str = "data/parquet"):
    """Allocate a permanent serial and persist M1 Bid rows with a receipt."""
    if not dataset.bars:
        raise ValueError("cannot register an empty M1 dataset")
    identity = catalog.reserve(
        dataset_type="M1_BID_OHLC",
        instrument=dataset.instrument,
        source_id=dataset.source_id,
        source_sha256=dataset.source_file_sha256,
    )
    rows = []
    timestamps = []
    for bar in dataset.bars:
        row = asdict(bar)
        row["timestamp"] = bar.timestamp.isoformat()
        rows.append(row)
        timestamps.append(bar.timestamp)
    receipt = catalog.commit_ingestion(
        identity,
        rows=rows,
        timestamps=timestamps,
        missing_interval_count=len(dataset.missing_minutes),
        output_root=output_root,
        write_parquet=write_parquet,
        metadata={
            "price_side": "BID",
            "timeframe": "M1",
            "timestamp_semantics": "bar_open_utc",
            "missing_minutes": [stamp.isoformat() for stamp in dataset.missing_minutes[:100]],
            "missing_minutes_truncated": len(dataset.missing_minutes) > 100,
        },
    )
    return identity, receipt
