"""Validated, immutable contracts shared by scanner and forecast modules."""
from __future__ import annotations
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from math import isfinite
from types import MappingProxyType
from typing import Optional


def _utc(value: datetime, field_name: str) -> None:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{field_name} must be timezone-aware")
    if value.utcoffset().total_seconds() != 0:
        raise ValueError(f"{field_name} must be expressed in UTC")


@dataclass(frozen=True, slots=True)
class MarketBar:
    instrument: str
    venue: str
    timeframe: str
    timestamp: datetime
    received_at: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float = 0.0
    volume_type: str = "unknown"
    is_closed: bool = True
    source_id: Optional[str] = None

    def __post_init__(self) -> None:
        if not self.instrument.strip() or not self.venue.strip() or not self.timeframe.strip():
            raise ValueError("instrument, venue and timeframe are required")
        _utc(self.timestamp, "timestamp")
        _utc(self.received_at, "received_at")
        if self.received_at < self.timestamp:
            raise ValueError("received_at cannot precede event timestamp")
        values = (self.open, self.high, self.low, self.close, self.volume)
        if not all(isfinite(v) for v in values):
            raise ValueError("OHLCV values must be finite")
        if self.volume < 0:
            raise ValueError("volume cannot be negative")
        if self.volume_type not in {"tick", "exchange_traded", "unknown"}:
            raise ValueError("volume_type must be tick, exchange_traded or unknown")
        if self.high < max(self.open, self.close, self.low):
            raise ValueError("high must be >= open, close and low")
        if self.low > min(self.open, self.close, self.high):
            raise ValueError("low must be <= open, close and high")


class ForecastDirection(str, Enum):
    BULLISH = "bullish"
    BEARISH = "bearish"
    NEUTRAL = "neutral"


@dataclass(frozen=True, slots=True)
class ForecastRecord:
    forecast_id: str
    instrument: str
    venue: str
    timeframe: str
    horizon_bars: int
    issued_at: datetime
    data_cutoff_at: datetime
    data_received_cutoff_at: datetime
    model_name: str
    model_version: str
    expected_return: float
    volatility_forecast: float
    lower_quantile: float
    median_quantile: float
    upper_quantile: float
    predicted_direction: ForecastDirection
    confidence: Optional[float] = None
    actual_return: Optional[float] = None
    evaluation_status: str = "pending"
    metadata: Mapping[str, object] = field(default_factory=dict)

    def __post_init__(self) -> None:
        for name in ("issued_at", "data_cutoff_at", "data_received_cutoff_at"):
            _utc(getattr(self, name), name)
        if self.data_cutoff_at > self.data_received_cutoff_at:
            raise ValueError("data receipt cutoff cannot precede market event cutoff")
        if self.data_received_cutoff_at > self.issued_at:
            raise ValueError("forecast cannot use data received after issue time")
        if self.horizon_bars < 1:
            raise ValueError("horizon_bars must be >= 1")
        nums = (self.expected_return, self.volatility_forecast, self.lower_quantile,
                self.median_quantile, self.upper_quantile)
        if not all(isfinite(x) for x in nums):
            raise ValueError("forecast values must be finite")
        if self.volatility_forecast < 0:
            raise ValueError("volatility forecast cannot be negative")
        if not self.lower_quantile <= self.median_quantile <= self.upper_quantile:
            raise ValueError("quantiles must be ordered")
        if self.confidence is not None and not 0 <= self.confidence <= 1:
            raise ValueError("confidence must be between 0 and 1")
        object.__setattr__(self, "metadata", MappingProxyType(dict(self.metadata)))


class SetupState(str, Enum):
    WATCHLIST = "watchlist"
    CONFIRMED = "confirmed"
    INVALIDATED = "invalidated"
    EXPIRED = "expired"


@dataclass(frozen=True, slots=True)
class SetupCandidate:
    setup_id: str
    instrument: str
    venue: str
    timeframe: str
    setup_type: str
    direction: str
    detected_at: datetime
    evidence_score: int
    evidence: Mapping[str, object]
    reference_level: float
    invalidation_level: float
    entry_zone_low: Optional[float] = None
    entry_zone_high: Optional[float] = None
    state: SetupState = SetupState.WATCHLIST
    rule_version: str = "deterministic-v1"

    def __post_init__(self) -> None:
        _utc(self.detected_at, "detected_at")
        if not 0 <= self.evidence_score <= 100:
            raise ValueError("evidence_score must be between 0 and 100")
        if self.direction not in {"bullish", "bearish"}:
            raise ValueError("direction must be bullish or bearish")
        levels = [self.reference_level, self.invalidation_level]
        levels.extend(x for x in (self.entry_zone_low, self.entry_zone_high) if x is not None)
        if not all(isfinite(x) for x in levels):
            raise ValueError("setup price levels must be finite")
        if (self.entry_zone_low is None) != (self.entry_zone_high is None):
            raise ValueError("entry zone requires both low and high")
        if self.entry_zone_low is not None and self.entry_zone_low > self.entry_zone_high:
            raise ValueError("entry zone low cannot exceed high")
        object.__setattr__(self, "evidence", MappingProxyType(dict(self.evidence)))
