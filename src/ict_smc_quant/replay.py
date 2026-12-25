"""Historical replay utilities for deterministic scanner/forecast evaluation."""
from __future__ import annotations
from dataclasses import dataclass, replace
from typing import Iterable
from .contracts import ForecastRecord, MarketBar, SetupCandidate
from .forecast import forecast_baselines
from .scanner import ScannerConfig, scan_bars


@dataclass(frozen=True, slots=True)
class ReplayResult:
    forecasts: tuple[ForecastRecord, ...]
    setups: tuple[SetupCandidate, ...]
    evaluated_forecasts: int
    skipped_forecasts: int


def replay_history(bars: Iterable[MarketBar], *, lookback_bars: int = 50,
                   horizon_bars: int = 1,
                   scanner_config: ScannerConfig | None = None) -> ReplayResult:
    """Walk forward; future bars are used only to score already-issued forecasts."""
    data = list(bars)
    if any(not b.is_closed for b in data):
        raise ValueError("replay accepts closed bars only")
    if any(data[i].timestamp >= data[i + 1].timestamp for i in range(len(data) - 1)):
        raise ValueError("bars must be strictly chronological")
    if lookback_bars < 2 or horizon_bars < 1:
        raise ValueError("lookback_bars must be >= 2 and horizon_bars >= 1")
    if len(data) < lookback_bars + horizon_bars:
        return ReplayResult((), tuple(scan_bars(data, scanner_config)), 0, 0)
    forecasts: list[ForecastRecord] = []
    evaluated = skipped = 0
    for cutoff_index in range(lookback_bars - 1, len(data) - horizon_bars):
        history = data[:cutoff_index + 1]
        issue_time = history[-1].received_at
        current = history[-1].close
        future_bar = data[cutoff_index + horizon_bars]
        if current <= 0 or future_bar.received_at <= issue_time:
            skipped += 2
            continue
        actual = future_bar.close / current - 1.0
        for record in forecast_baselines(history, horizon_bars, issued_at=issue_time):
            forecasts.append(replace(record, actual_return=actual, evaluation_status="evaluated"))
            evaluated += 1
    setups = tuple(scan_bars(data, scanner_config))
    return ReplayResult(tuple(forecasts), setups, evaluated, skipped)
