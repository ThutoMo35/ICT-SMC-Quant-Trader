"""Adapters from validated historical datasets into research contracts."""
from __future__ import annotations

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
