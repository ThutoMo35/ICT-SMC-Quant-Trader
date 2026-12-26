"""Validated ingestion for one-minute Bid OHLC CSV files.

Research-only: no network, broker, account or order access. This contract
never manufactures Ask prices or spreads.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import csv
import gzip
import hashlib
import math
from pathlib import Path
from typing import TextIO

UTC = timezone.utc
ONE_MINUTE = timedelta(minutes=1)


@dataclass(frozen=True, slots=True)
class M1BidBar:
    instrument: str
    source_id: str
    timestamp: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float | None
    sequence: int
    source_file_sha256: str

    def __post_init__(self) -> None:
        if not self.instrument.strip() or not self.source_id.strip():
            raise ValueError("instrument and source_id are required")
        if self.timestamp.tzinfo is None or self.timestamp.utcoffset() != timedelta(0):
            raise ValueError("bar timestamp must be timezone-aware UTC")
        prices = (self.open, self.high, self.low, self.close)
        if not all(math.isfinite(v) and v > 0 for v in prices):
            raise ValueError("OHLC prices must be positive and finite")
        if self.high < max(self.open, self.close, self.low):
            raise ValueError("high must be >= open, close and low")
        if self.low > min(self.open, self.close, self.high):
            raise ValueError("low must be <= open, close and high")
        if self.volume is not None and (not math.isfinite(self.volume) or self.volume < 0):
            raise ValueError("volume must be finite and non-negative")
        if self.sequence < 0 or len(self.source_file_sha256) != 64:
            raise ValueError("invalid sequence or SHA-256 provenance")


@dataclass(frozen=True, slots=True)
class M1BidDataset:
    instrument: str
    source_id: str
    bars: tuple[M1BidBar, ...]
    missing_minutes: tuple[datetime, ...]
    source_file_sha256: str

    @property
    def row_count(self) -> int:
        return len(self.bars)

    @property
    def start(self) -> datetime | None:
        return self.bars[0].timestamp if self.bars else None

    @property
    def end(self) -> datetime | None:
        return self.bars[-1].timestamp if self.bars else None


def sha256_file(path: str | Path, *, chunk_size: int = 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(chunk_size), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _timestamp_ms(value: str) -> datetime:
    raw = value.strip()
    if not raw or not raw.lstrip("-").isdigit():
        raise ValueError("timestamp must be Unix milliseconds")
    return datetime.fromtimestamp(int(raw) / 1000, tz=UTC)


def _column(row: dict[str, str], name: str) -> str:
    values = {key.strip().lower(): value for key, value in row.items() if key}
    value = values.get(name)
    if value is None or not value.strip():
        raise ValueError(f"missing required CSV column/value: {name}")
    return value.strip()


def load_m1_bid_csv(
    source: str | Path | TextIO,
    *,
    instrument: str,
    source_id: str = "dukascopy_m1_bid",
    source_file_sha256: str | None = None,
) -> M1BidDataset:
    """Load UTC millisecond Bid OHLC bars and report missing minute intervals.

    Required columns: timestamp, open, high, low, close. Optional: volume.
    Duplicate and out-of-order rows are rejected. Gaps are reported, not filled.
    """
    if not instrument.strip() or not source_id.strip():
        raise ValueError("instrument and source_id are required")
    close_after = False
    if hasattr(source, "read"):
        handle = source
        digest = source_file_sha256 or hashlib.sha256(b"").hexdigest()
    else:
        path = Path(source)
        digest = source_file_sha256 or sha256_file(path)
        handle = gzip.open(path, "rt", encoding="utf-8-sig", newline="") if path.suffix.lower() == ".gz" else path.open("r", encoding="utf-8-sig", newline="")
        close_after = True

    try:
        bars: list[M1BidBar] = []
        missing: list[datetime] = []
        previous: datetime | None = None
        reader = csv.DictReader(handle)
        for sequence, row in enumerate(reader):
            timestamp = _timestamp_ms(_column(row, "timestamp"))
            if previous is not None:
                if timestamp == previous:
                    raise ValueError(f"duplicate M1 timestamp: {timestamp.isoformat()}")
                if timestamp < previous:
                    raise ValueError("M1 CSV rows must be chronological")
                cursor = previous + ONE_MINUTE
                while cursor < timestamp:
                    missing.append(cursor)
                    cursor += ONE_MINUTE
            volume_text = row.get("volume")
            volume = float(volume_text) if volume_text is not None and volume_text.strip() else None
            bars.append(M1BidBar(
                instrument=instrument,
                source_id=source_id,
                timestamp=timestamp,
                open=float(_column(row, "open")),
                high=float(_column(row, "high")),
                low=float(_column(row, "low")),
                close=float(_column(row, "close")),
                volume=volume,
                sequence=sequence,
                source_file_sha256=digest,
            ))
            previous = timestamp
        return M1BidDataset(instrument, source_id, tuple(bars), tuple(missing), digest)
    finally:
        if close_after:
            handle.close()
