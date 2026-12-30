"""Research-only price geometry; never a SetupCandidate or execution input.

Use the protected detector's exact pattern predicates without its eligibility
threshold. Keep volume observations distinct; do not equate tick counts and
traded volume or turn an observation into an approved signal.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from hashlib import sha256
from typing import Iterable

from .contracts import MarketBar
from .data_pipeline import completed_at
from .scanner import ScannerConfig, scan_bars

POLICY = "m15_fvg_bos_price_geometry_v1"
PATTERNS = frozenset(("fvg_continuation", "bos_continuation"))
_STEP = timedelta(minutes=15)
_CONFIG = ScannerConfig(minimum_evidence_score=0)


@dataclass(frozen=True, slots=True)
class StructureObservation:
    observation_id: str
    instrument: str
    venue: str
    timeframe: str
    pattern: str
    direction: str
    detected_at: datetime
    available_at: datetime
    price_score: int
    volume_type: str
    observed_volume: float
    reference_level: float
    invalidation_level: float
    zone: tuple[float, float] | None
    policy: str = POLICY
    execution_authorized: bool = False


def contiguous_m15_segments(bars: Iterable[MarketBar]) -> tuple[tuple[MarketBar, ...], ...]:
    """Validate the complete scope, then isolate gaps before either comparison."""
    data = tuple(bars)
    if not data:
        return ()
    scope = (data[0].instrument, data[0].venue)
    segments: list[list[MarketBar]] = []
    for i, bar in enumerate(data):
        if (bar.instrument, bar.venue) != scope or bar.timeframe != "M15":
            raise ValueError("one exact M15 instrument/venue series required")
        if (bar.is_closed is not True or bar.timestamp.timestamp() % 900 != 0
                or min(bar.open, bar.high, bar.low, bar.close) <= 0):
            raise ValueError("closed aligned positive M15 price bar required")
        if i and bar.timestamp <= data[i-1].timestamp:
            raise ValueError("bars must be strictly chronological")
        if not i or bar.timestamp - data[i-1].timestamp != _STEP:
            segments.append([])
        segments[-1].append(bar)
    return tuple(tuple(s) for s in segments)


def observe_structure(bars: Iterable[MarketBar]) -> tuple[StructureObservation, ...]:
    """Record FVG/BOS geometry independent of volume and scanner threshold.

    The price_score is the original component sum excluding volume, not
    calibrated confidence nor comparable to the protected eligibility threshold.
    Candle scoring intentionally still uses the third FVG candle in v1.
    """
    out = []
    for segment in contiguous_m15_segments(bars):
        index = {b.timestamp: i for i, b in enumerate(segment)}
        for item in scan_bars(segment, _CONFIG):
            if item.setup_type not in PATTERNS:
                continue
            i = index[item.detected_at]
            bar = segment[i]
            # Prior 20 bars cover scanner lookback, the ATR previous close,
            # and both earlier FVG candles. Include delayed source receipts.
            history = segment[i-_CONFIG.lookback:i+1]
            available = max(max(completed_at(b), b.received_at) for b in history)
            components = item.evidence["score_components"]
            score = sum(v for k, v in components.items() if k != "volume")
            observation_id = sha256(f"{POLICY}|{item.setup_id}".encode()).hexdigest()
            zone = ((item.entry_zone_low, item.entry_zone_high)
                    if item.entry_zone_low is not None else None)
            out.append(StructureObservation(observation_id, item.instrument,
                item.venue, item.timeframe, item.setup_type, item.direction,
                item.detected_at, available, score, bar.volume_type,
                bar.volume, item.reference_level, item.invalidation_level, zone))
    return tuple(out)
