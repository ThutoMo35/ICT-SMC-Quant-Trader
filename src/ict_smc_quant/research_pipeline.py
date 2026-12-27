"""Cohesive, research-only orchestration for deterministic market analysis.

This module joins existing contracts, data-quality checks, scanners and forecast
baselines. It emits immutable evidence events; it has no broker or order interface.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
import json
from typing import Iterable

from .contracts import ForecastRecord, MarketBar, SetupCandidate
from .forecast import forecast_baselines, return_diagnostics
from .scanner import ScannerConfig, scan_bars
from .temporal import TemporalContext, temporal_context
from .quant_evidence import ema_features, cci_features, FEATURE_VERSION
from .market_context import balance_of_power
from .supertrend import supertrend


PIPELINE_VERSION = "research-cycle-v5"


@dataclass(frozen=True, slots=True)
class DataQualityIssue:
    code: str
    severity: str
    message: str
    bar_index: int | None = None


@dataclass(frozen=True, slots=True)
class DataQualityReport:
    instrument: str
    venue: str
    timeframe: str
    bars_received: int
    bars_accepted: int
    issues: tuple[DataQualityIssue, ...]

    @property
    def passed(self) -> bool:
        return not any(issue.severity == "error" for issue in self.issues)


def validate_market_series(bars: Iterable[MarketBar]) -> DataQualityReport:
    """Validate one closed-bar series; never silently sort or repair input."""
    data = list(bars)
    if not data:
        raise ValueError("at least one market bar is required")
    identity = {(b.instrument, b.venue, b.timeframe) for b in data}
    if len(identity) != 1:
        raise ValueError("market series must contain one instrument/venue/timeframe")
    instrument, venue, timeframe = next(iter(identity))
    issues: list[DataQualityIssue] = []
    seen: set[tuple[str, str, str, datetime]] = set()
    for index, bar in enumerate(data):
        key = (bar.instrument, bar.venue, bar.timeframe, bar.timestamp)
        if key in seen:
            issues.append(DataQualityIssue("duplicate_bar", "error",
                                           "duplicate event-time bar", index))
        seen.add(key)
        if not bar.is_closed:
            issues.append(DataQualityIssue("bar_not_closed", "error",
                                           "research pipeline accepts closed bars only", index))
        if index and bar.timestamp <= data[index - 1].timestamp:
            issues.append(DataQualityIssue("non_monotonic_time", "error",
                                           "bars must be strictly chronological", index))
        if bar.received_at < bar.timestamp:
            issues.append(DataQualityIssue("invalid_receipt_time", "error",
                                           "receipt time precedes event time", index))
    accepted = len(data) if not any(x.severity == "error" for x in issues) else 0
    return DataQualityReport(instrument, venue, timeframe, len(data), accepted, tuple(issues))


@dataclass(frozen=True, slots=True)
class ResearchEvent:
    event_id: str
    event_type: str
    occurred_at: datetime
    instrument: str
    venue: str
    timeframe: str
    source_digest: str
    pipeline_version: str
    payload_digest: str


@dataclass(frozen=True, slots=True)
class ResearchCycle:
    cycle_id: str
    pipeline_version: str
    issued_at: datetime
    data_quality: DataQualityReport
    forecasts: tuple[ForecastRecord, ...]
    setups: tuple[SetupCandidate, ...]
    events: tuple[ResearchEvent, ...]
    status: str
    dataset_serial: str | None = None
    temporal: TemporalContext | None = None
    quantitative_features: tuple[tuple[str, float | None], ...] = ()


def _digest(value: object) -> str:
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":"),
                         default=lambda obj: obj.isoformat() if isinstance(obj, datetime) else str(obj))
    return sha256(encoded.encode("utf-8")).hexdigest()


def _bar_digest(bars: list[MarketBar]) -> str:
    return _digest([
        {name: getattr(bar, name) for name in bar.__dataclass_fields__}
        for bar in bars
    ])


def run_research_cycle(
    bars: Iterable[MarketBar],
    *,
    issued_at: datetime | None = None,
    horizon_bars: int = 1,
    scanner_config: ScannerConfig | None = None,
    dataset_serial: str | None = None,
) -> ResearchCycle:
    """Run data validation, forecast baselines and setup scan as one traceable cycle.

    Invalid input is rejected before analytics. The function is deterministic for
    identical inputs and issue time. Outputs are advisory research artifacts only.
    """
    data = list(bars)
    quality = validate_market_series(data)
    if not quality.passed:
        codes = ", ".join(sorted({issue.code for issue in quality.issues
                                  if issue.severity == "error"}))
        raise ValueError(f"market data failed quality gate: {codes}")
    issued = issued_at or datetime.now(timezone.utc)
    if issued.tzinfo is None or issued.utcoffset() is None or issued.utcoffset().total_seconds() != 0:
        raise ValueError("issued_at must be timezone-aware UTC")
    if max(bar.received_at for bar in data) > issued:
        raise ValueError("issue time precedes an input receipt time")

    forecasts = tuple(forecast_baselines(data, horizon_bars, issued_at=issued))
    setups = tuple(scan_bars(data, scanner_config))
    source_digest = _bar_digest(data)
    cycle_identity = _digest({
        "pipeline": PIPELINE_VERSION,
        "source": source_digest,
        "dataset_serial": dataset_serial,
        "issued_at": issued,
        "horizon_bars": horizon_bars,
        "scanner_config": scanner_config or ScannerConfig(),
    })
    events: list[ResearchEvent] = []
    for forecast in forecasts:
        payload = {
            "forecast_id": forecast.forecast_id,
            "model": forecast.model_name,
            "model_version": forecast.model_version,
            "expected_return": forecast.expected_return,
            "volatility_forecast": forecast.volatility_forecast,
        }
        events.append(ResearchEvent(
            _digest((cycle_identity, "forecast", payload))[:32], "forecast_issued",
            issued, forecast.instrument, forecast.venue, forecast.timeframe,
            source_digest, PIPELINE_VERSION, _digest(payload),
        ))
    for setup in setups:
        payload = {
            "setup_id": setup.setup_id, "setup_type": setup.setup_type,
            "direction": setup.direction, "evidence_score": setup.evidence_score,
            "rule_version": setup.rule_version, "evidence": dict(setup.evidence),
        }
        events.append(ResearchEvent(
            _digest((cycle_identity, "setup", payload))[:32], "setup_detected",
            setup.detected_at, setup.instrument, setup.venue, setup.timeframe,
            source_digest, PIPELINE_VERSION, _digest(payload),
        ))
    features = tuple((f"ema_{n}", v) for n,v in ema_features(data, issued).items()) + (("balance_of_power_20", balance_of_power(data)),)
    st, trend = supertrend(data, issued)[-1]
    features += (("supertrend_10_3", st), ("supertrend_direction_10_3", trend))
    features += tuple(cci_features(data, issued).items())
    features += tuple(return_diagnostics(data, issued).items())
    payload = {"version": FEATURE_VERSION + "+supertrend-v1+return-diagnostics-v1", "features": features}
    events.append(ResearchEvent(
        _digest((cycle_identity, "quantitative_features", payload))[:32],
        "quantitative_features", issued, quality.instrument, quality.venue,
        quality.timeframe, source_digest, PIPELINE_VERSION, _digest(payload),
    ))
    events.sort(key=lambda event: (event.occurred_at, event.event_type, event.event_id))
    return ResearchCycle(
        cycle_identity[:32], PIPELINE_VERSION, issued, quality, forecasts, setups,
        tuple(events), "research_complete", dataset_serial, temporal_context(issued), features,
    )
