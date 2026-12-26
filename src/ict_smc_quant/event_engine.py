"""Deterministic event envelopes and historical replay primitives.

The same closed-bar scanner is used for batch research and incremental replay.
This module is research-only: it has no broker adapter and cannot submit orders.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from hashlib import sha256
import json
import sqlite3
from typing import Iterable, Iterator

from .contracts import MarketBar, SetupCandidate
from .scanner import ScannerConfig, scan_bars


@dataclass(frozen=True, slots=True)
class MarketBarEvent:
    event_id: str
    bar: MarketBar


@dataclass(frozen=True, slots=True)
class ScannerSetupEvent:
    event_id: str
    setup: SetupCandidate


def setup_candidate_hash(setup: SetupCandidate) -> str:
    """Stable content hash over the complete scanner candidate contract."""
    payload = {
        "setup_id": setup.setup_id, "instrument": setup.instrument,
        "venue": setup.venue, "timeframe": setup.timeframe,
        "setup_type": setup.setup_type, "direction": setup.direction,
        "detected_at": setup.detected_at.isoformat(),
        "evidence_score": setup.evidence_score,
        "evidence": dict(setup.evidence),
        "reference_level": setup.reference_level,
        "invalidation_level": setup.invalidation_level,
        "entry_zone_low": setup.entry_zone_low,
        "entry_zone_high": setup.entry_zone_high,
        "state": getattr(setup.state, "value", setup.state),
        "rule_version": setup.rule_version,
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return sha256(encoded.encode("utf-8")).hexdigest()


def bar_event(bar: MarketBar) -> MarketBarEvent:
    raw = "|".join((bar.instrument, bar.venue, bar.timeframe,
                    bar.timestamp.isoformat(), bar.received_at.isoformat(),
                    str(bar.open), str(bar.high), str(bar.low), str(bar.close),
                    str(bar.volume), bar.volume_type, str(bar.is_closed),
                    bar.source_id or ""))
    return MarketBarEvent(sha256(raw.encode()).hexdigest(), bar)


def replay_incremental(
    bars: Iterable[MarketBar], config: ScannerConfig | None = None
) -> Iterator[ScannerSetupEvent]:
    """Emit newly observable candidates after each closed bar arrives.

    Scanner implementation is shared with batch research; no separate live
    strategy logic is introduced. Only candidates detected on the current
    event are emitted.
    """
    history: list[MarketBar] = []
    emitted: set[str] = set()
    for bar in bars:
        if not bar.is_closed:
            raise ValueError("event replay accepts closed bars only")
        history.append(bar)
        for setup in scan_bars(history, config):
            if setup.detected_at == bar.timestamp and setup.setup_id not in emitted:
                emitted.add(setup.setup_id)
                yield ScannerSetupEvent(setup_candidate_hash(setup), setup)


def replay_sqlite_bars(connection: sqlite3.Connection) -> Iterator[MarketBar]:
    """Read the documented replay table in strict chronological order."""
    rows = connection.execute(
        """SELECT instrument, venue, timeframe, timestamp, received_at,
                  open, high, low, close, volume, volume_type, is_closed, source_id
           FROM market_bars ORDER BY timestamp, instrument, venue, timeframe"""
    )
    from datetime import datetime
    for row in rows:
        instrument, venue, timeframe, timestamp, received_at, o, h, l, c, volume, volume_type, closed, source_id = row
        yield MarketBar(
            instrument=instrument, venue=venue, timeframe=timeframe,
            timestamp=datetime.fromisoformat(timestamp),
            received_at=datetime.fromisoformat(received_at),
            open=o, high=h, low=l, close=c, volume=volume,
            volume_type=volume_type, is_closed=bool(closed), source_id=source_id,
        )


def create_replay_schema(connection: sqlite3.Connection) -> None:
    """Create an isolated research replay table; not the canonical production DB."""
    connection.execute(
        """CREATE TABLE IF NOT EXISTS market_bars (
            instrument TEXT NOT NULL, venue TEXT NOT NULL, timeframe TEXT NOT NULL,
            timestamp TEXT NOT NULL, received_at TEXT NOT NULL,
            open REAL NOT NULL, high REAL NOT NULL, low REAL NOT NULL, close REAL NOT NULL,
            volume REAL NOT NULL, volume_type TEXT NOT NULL, is_closed INTEGER NOT NULL,
            source_id TEXT, PRIMARY KEY(instrument, venue, timeframe, timestamp)
        )"""
    )
    connection.commit()
