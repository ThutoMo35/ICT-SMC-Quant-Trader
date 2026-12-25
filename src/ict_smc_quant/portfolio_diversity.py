"""Algory-inspired portfolio diversity, account heat and strategy health.

Research-only analytics. No strategy generation, broker access, order routing,
risk-limit changes or automatic strategy replacement.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import isfinite, sqrt
from statistics import mean
from typing import Iterable, Mapping, Sequence


def _hhi(labels: Iterable[str]) -> float | None:
    values = [str(x) for x in labels if str(x)]
    if not values:
        return None
    counts: dict[str, int] = {}
    for value in values:
        counts[value] = counts.get(value, 0) + 1
    return sum((count / len(values)) ** 2 for count in counts.values())


def _pearson(left: Sequence[float], right: Sequence[float]) -> float | None:
    if len(left) != len(right) or len(left) < 2:
        return None
    if not all(isfinite(float(x)) for x in (*left, *right)):
        raise ValueError("returns must be finite")
    lm, rm = mean(left), mean(right)
    ld = [x - lm for x in left]
    rd = [x - rm for x in right]
    denom = sqrt(sum(x*x for x in ld) * sum(x*x for x in rd))
    return sum(x*y for x, y in zip(ld, rd)) / denom if denom > 0 else None


@dataclass(frozen=True, slots=True)
class StrategyDescriptor:
    strategy_id: str
    instrument: str
    timeframe: str
    archetype: str

    def __post_init__(self) -> None:
        if any(not value.strip() for value in (
            self.strategy_id, self.instrument, self.timeframe, self.archetype
        )):
            raise ValueError("strategy descriptor fields must be non-empty")


@dataclass(frozen=True, slots=True)
class PortfolioDiversityReport:
    strategy_count: int
    aligned_periods: int
    correlation_matrix: dict[str, dict[str, float | None]]
    average_absolute_correlation: float | None
    maximum_absolute_correlation: float | None
    instrument_hhi: float | None
    timeframe_hhi: float | None
    archetype_hhi: float | None
    diversity_score: float | None
    grade: str | None
    warnings: tuple[str, ...]


def portfolio_diversity(
    returns_by_strategy: Mapping[str, Mapping[str, float]],
    descriptors: Iterable[StrategyDescriptor],
    *,
    minimum_aligned_periods: int = 20,
    high_correlation_threshold: float = 0.90,
) -> PortfolioDiversityReport:
    """Compare strategy periodic returns on shared timestamps.

    Mapping keys are UTC timestamp strings (canonical sortable ISO-8601).
    Returns must already be flow-adjusted, net of known costs, and sampled at
    the same cadence. Missing timestamps are excluded pairwise, never filled
    with zero. The score is a transparent diagnostic, not a performance score.
    """
    if minimum_aligned_periods < 2:
        raise ValueError("minimum_aligned_periods must be at least 2")
    if not 0 < high_correlation_threshold <= 1:
        raise ValueError("high_correlation_threshold must be in (0, 1]")
    desc = list(descriptors)
    ids = [item.strategy_id for item in desc]
    if len(ids) != len(set(ids)):
        raise ValueError("strategy descriptors must have unique strategy_id values")
    if set(ids) != set(returns_by_strategy):
        raise ValueError("descriptors and return-series strategy IDs must match")
    for strategy_id, series in returns_by_strategy.items():
        if not series:
            raise ValueError(f"{strategy_id} has no return observations")
        for timestamp, value in series.items():
            if not timestamp or not isfinite(float(value)):
                raise ValueError("return series requires timestamps and finite values")
    matrix: dict[str, dict[str, float | None]] = {key: {} for key in ids}
    pair_values: list[float] = []
    aligned_counts: list[int] = []
    warnings: list[str] = []
    for i, left_id in enumerate(ids):
        for right_id in ids[i:]:
            common = sorted(set(returns_by_strategy[left_id]) & set(returns_by_strategy[right_id]))
            aligned_counts.append(len(common))
            corr = 1.0 if left_id == right_id and len(common) >= 2 else (
                _pearson([returns_by_strategy[left_id][t] for t in common],
                         [returns_by_strategy[right_id][t] for t in common])
                if len(common) >= minimum_aligned_periods else None
            )
            matrix[left_id][right_id] = corr
            matrix[right_id][left_id] = corr
            if left_id != right_id and corr is not None:
                pair_values.append(abs(corr))
                if abs(corr) >= high_correlation_threshold:
                    warnings.append(f"Highly correlated pair: {left_id} / {right_id} ({corr:.3f})")
    min_aligned = min(aligned_counts) if aligned_counts else 0
    if len(ids) < 2:
        warnings.append("At least two strategies are required for portfolio diversification analysis")
    if min_aligned < minimum_aligned_periods:
        warnings.append("Insufficient common return history; correlation-based score withheld")
    instrument_hhi = _hhi(item.instrument for item in desc)
    timeframe_hhi = _hhi(item.timeframe for item in desc)
    archetype_hhi = _hhi(item.archetype for item in desc)
    avg_corr = mean(pair_values) if pair_values else None
    max_corr = max(pair_values) if pair_values else None
    score = None
    grade = None
    if len(ids) >= 2 and min_aligned >= minimum_aligned_periods and avg_corr is not None:
        # Five equally weighted diagnostic axes. Correlation contributes 40%;
        # concentration across instrument/timeframe/archetype contributes 20% each.
        score = 100.0 * (
            0.40 * (1.0 - min(avg_corr, 1.0))
            + 0.20 * (1.0 - (instrument_hhi or 0.0))
            + 0.20 * (1.0 - (timeframe_hhi or 0.0))
            + 0.20 * (1.0 - (archetype_hhi or 0.0))
        )
        grade = ("A" if score >= 75 else "B" if score >= 60 else
                 "C" if score >= 45 else "D" if score >= 30 else "E")
    return PortfolioDiversityReport(
        strategy_count=len(ids), aligned_periods=min_aligned,
        correlation_matrix=matrix, average_absolute_correlation=avg_corr,
        maximum_absolute_correlation=max_corr, instrument_hhi=instrument_hhi,
        timeframe_hhi=timeframe_hhi, archetype_hhi=archetype_hhi,
        diversity_score=score, grade=grade, warnings=tuple(warnings),
    )


@dataclass(frozen=True, slots=True)
class OpenPositionRisk:
    position_id: str
    strategy_id: str
    instrument: str
    risk_amount: float

    def __post_init__(self) -> None:
        if any(not x.strip() for x in (self.position_id, self.strategy_id, self.instrument)):
            raise ValueError("position, strategy and instrument identifiers are required")
        if not isfinite(float(self.risk_amount)) or self.risk_amount < 0:
            raise ValueError("risk_amount must be finite and non-negative")


@dataclass(frozen=True, slots=True)
class AccountHeatReport:
    equity: float
    open_position_count: int
    total_open_risk: float
    account_heat_pct: float
    risk_by_strategy: dict[str, float]
    risk_by_instrument: dict[str, float]
    duplicate_instrument_positions: tuple[str, ...]
    exceeds_configured_limit: bool | None


def account_heat(
    positions: Iterable[OpenPositionRisk],
    *,
    equity: float,
    configured_heat_limit_pct: float | None = None,
) -> AccountHeatReport:
    """Worst-case stop-loss risk if every listed position hits its stop.

    This is a conservative sum, not a correlated-loss forecast. It does not
    net hedges, assume stop execution at the exact stop price, or authorize trades.
    """
    if not isfinite(float(equity)) or equity <= 0:
        raise ValueError("equity must be finite and positive")
    if configured_heat_limit_pct is not None and (
        not isfinite(float(configured_heat_limit_pct)) or configured_heat_limit_pct < 0
    ):
        raise ValueError("configured_heat_limit_pct must be finite and non-negative")
    rows = list(positions)
    ids = [row.position_id for row in rows]
    if len(ids) != len(set(ids)):
        raise ValueError("position_id values must be unique")
    by_strategy: dict[str, float] = {}
    by_instrument: dict[str, float] = {}
    counts: dict[str, int] = {}
    for row in rows:
        by_strategy[row.strategy_id] = by_strategy.get(row.strategy_id, 0.0) + row.risk_amount
        by_instrument[row.instrument] = by_instrument.get(row.instrument, 0.0) + row.risk_amount
        counts[row.instrument] = counts.get(row.instrument, 0) + 1
    total = sum(row.risk_amount for row in rows)
    heat = 100.0 * total / equity
    return AccountHeatReport(
        equity=float(equity), open_position_count=len(rows), total_open_risk=total,
        account_heat_pct=heat, risk_by_strategy=by_strategy,
        risk_by_instrument=by_instrument,
        duplicate_instrument_positions=tuple(sorted(k for k, v in counts.items() if v > 1)),
        exceeds_configured_limit=(heat > configured_heat_limit_pct
                                  if configured_heat_limit_pct is not None else None),
    )


@dataclass(frozen=True, slots=True)
class StrategyHealthReport:
    strategy_id: str
    status: str
    baseline_trades: int
    recent_trades: int
    baseline_expectancy: float | None
    recent_expectancy: float | None
    expectancy_change: float | None
    warning: str | None


def strategy_health(
    strategy_id: str,
    baseline_net_r: Sequence[float],
    recent_net_r: Sequence[float],
    *,
    minimum_recent_trades: int = 15,
    deterioration_threshold: float = 0.25,
) -> StrategyHealthReport:
    """Flag statistical deterioration; never automatically disable/replace."""
    if not strategy_id.strip():
        raise ValueError("strategy_id is required")
    if minimum_recent_trades < 1:
        raise ValueError("minimum_recent_trades must be positive")
    if not 0 <= deterioration_threshold < 1:
        raise ValueError("deterioration_threshold must be in [0, 1)")
    for values in (baseline_net_r, recent_net_r):
        if not all(isfinite(float(value)) for value in values):
            raise ValueError("trade R values must be finite")
    baseline = mean(baseline_net_r) if baseline_net_r else None
    recent = mean(recent_net_r) if recent_net_r else None
    if baseline is None or len(recent_net_r) < minimum_recent_trades:
        return StrategyHealthReport(strategy_id, "INSUFFICIENT_DATA",
            len(baseline_net_r), len(recent_net_r), baseline, recent, None,
            "Insufficient baseline or recent trades for a health verdict")
    change = (recent - baseline) / abs(baseline) if baseline != 0 else None
    if recent < 0:
        status, warning = "NEGATIVE_EXPECTANCY", "Recent net expectancy is negative; review required"
    elif change is not None and change <= -deterioration_threshold:
        status, warning = "WEAKENING", "Recent expectancy has deteriorated beyond the configured threshold"
    else:
        status, warning = "HOLDING", None
    return StrategyHealthReport(strategy_id, status, len(baseline_net_r),
        len(recent_net_r), baseline, recent, change, warning)
