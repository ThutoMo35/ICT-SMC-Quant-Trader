"""Advanced risk analytics and statistical backtests.

All return inputs are periodic simple returns (e.g. 0.01 = +1%). Loss VaR
and Expected Shortfall are reported as positive loss magnitudes. These are
historical estimators, not guarantees; use representative, point-in-time data.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import ceil, erfc, exp, isfinite, log, sqrt
from statistics import mean
from typing import Iterable


def _series(values: Iterable[float], name: str) -> list[float]:
    data = list(values)
    if not data or not all(isfinite(x) for x in data):
        raise ValueError(f"{name} must be a non-empty finite series")
    return data


def _quantile(values: list[float], q: float) -> float:
    ordered = sorted(values)
    pos = (len(ordered) - 1) * q
    lo = int(pos)
    hi = min(lo + 1, len(ordered) - 1)
    return ordered[lo] + (ordered[hi] - ordered[lo]) * (pos - lo)


def _chi2_sf_1(stat: float) -> float:
    return erfc(sqrt(max(0.0, stat) / 2.0))


def _chi2_sf_2(stat: float) -> float:
    # Survival function for chi-square with 2 degrees of freedom.
    return exp(-max(0.0, stat) / 2.0)


@dataclass(frozen=True, slots=True)
class TailRisk:
    confidence: float
    var_loss: float
    expected_shortfall: float
    observations: int
    method: str = "historical"


def historical_tail_risk(returns: Iterable[float], confidence: float = 0.95) -> TailRisk:
    """Historical one-period VaR/ES using the worst empirical tail observations.

    VaR uses linear-interpolated empirical quantiles. ES averages the worst
    ceil((1-confidence)*n) realized losses, avoiding an empty tail when every
    observation is profitable and avoiding a VaR interpolation/tail mismatch.
    Reported risk magnitudes are floored at zero.
    """
    data = _series(returns, "returns")
    if not 0.5 < confidence < 1:
        raise ValueError("confidence must be between 0.5 and 1")
    losses = [-x for x in data]
    var = max(0.0, _quantile(losses, confidence))
    tail_count = max(1, ceil((1.0 - confidence) * len(losses)))
    worst_losses = sorted(losses, reverse=True)[:tail_count]
    expected_shortfall = max(0.0, mean(worst_losses))
    return TailRisk(confidence, var, expected_shortfall, len(data))


@dataclass(frozen=True, slots=True)
class RiskAdjustedMetrics:
    observations: int
    total_return: float
    annualized_return: float
    annualized_volatility: float
    sharpe_ratio: float | None
    sortino_ratio: float | None
    max_drawdown: float
    max_drawdown_duration: int
    calmar_ratio: float | None
    ulcer_index: float


def risk_adjusted_metrics(returns: Iterable[float], periods_per_year: int = 252,
                          risk_free_per_period: float = 0.0,
                          minimum_acceptable_return: float = 0.0) -> RiskAdjustedMetrics:
    """Compute return, volatility and path-dependent drawdown diagnostics."""
    data = _series(returns, "returns")
    if periods_per_year < 1 or not isfinite(risk_free_per_period) or not isfinite(minimum_acceptable_return):
        raise ValueError("invalid annualization or return threshold")
    if any(x <= -1 for x in data):
        raise ValueError("simple returns must be greater than -100%")
    wealth = peak = 1.0
    max_dd = 0.0
    duration = current_duration = 0
    squared_drawdowns = []
    for ret in data:
        wealth *= 1 + ret
        peak = max(peak, wealth)
        dd = (peak - wealth) / peak if peak else 0.0
        squared_drawdowns.append(dd * dd)
        if dd > 0:
            current_duration += 1
            duration = max(duration, current_duration)
        else:
            current_duration = 0
        max_dd = max(max_dd, dd)
    total = wealth - 1
    annualized = wealth ** (periods_per_year / len(data)) - 1 if wealth > 0 else -1.0
    excess = [x - risk_free_per_period for x in data]
    vol = (sum((x - mean(data)) ** 2 for x in data) / (len(data) - 1)) ** 0.5 if len(data) > 1 else 0.0
    downside = [min(0.0, x - minimum_acceptable_return) for x in data]
    downside_dev = sqrt(sum(x * x for x in downside) / len(data))
    sharpe = (mean(excess) / vol * sqrt(periods_per_year)) if vol > 0 else None
    sortino = ((mean(data) - minimum_acceptable_return) / downside_dev * sqrt(periods_per_year)) if downside_dev > 0 else None
    calmar = annualized / max_dd if max_dd > 0 else None
    ulcer = sqrt(mean(squared_drawdowns))
    return RiskAdjustedMetrics(len(data), total, annualized, vol * sqrt(periods_per_year),
                               sharpe, sortino, max_dd, duration, calmar, ulcer)


@dataclass(frozen=True, slots=True)
class CoverageBacktest:
    observations: int
    breaches: int
    expected_breaches: float
    kupiec_lr: float
    kupiec_p_value: float
    independence_lr: float
    independence_p_value: float
    conditional_coverage_lr: float
    conditional_coverage_p_value: float


def var_coverage_backtest(realized_returns: Iterable[float], var_loss: Iterable[float],
                          confidence: float = 0.95) -> CoverageBacktest:
    """Kupiec unconditional + Christoffersen independence/conditional coverage tests.

    A breach occurs when realized return is below -VaR loss. Supply strictly
    aligned, genuinely out-of-sample VaR forecasts. Asymptotic chi-square tests
    can be unreliable with few observations or zero transition counts.
    """
    rets = _series(realized_returns, "realized_returns")
    vars_ = _series(var_loss, "var_loss")
    if len(rets) != len(vars_) or not 0.5 < confidence < 1:
        raise ValueError("series must align and confidence must be between 0.5 and 1")
    if any(v < 0 for v in vars_):
        raise ValueError("VaR loss magnitudes cannot be negative")
    hits = [int(r < -v) for r, v in zip(rets, vars_)]
    n, x = len(hits), sum(hits)
    p = 1 - confidence
    eps = 1e-12

    def bernoulli_ll(successes: int, total: int, prob: float) -> float:
        prob = min(1 - eps, max(eps, prob))
        failures = total - successes
        return successes * log(prob) + failures * log(1 - prob)

    phat = x / n
    lr_uc = max(0.0, -2 * (bernoulli_ll(x, n, p) - bernoulli_ll(x, n, phat)))
    n00 = n01 = n10 = n11 = 0
    for prev, curr in zip(hits, hits[1:]):
        if prev == 0 and curr == 0: n00 += 1
        elif prev == 0 and curr == 1: n01 += 1
        elif prev == 1 and curr == 0: n10 += 1
        else: n11 += 1
    total0, total1 = n00 + n01, n10 + n11
    transitions = n00 + n01 + n10 + n11
    p01 = n01 / total0 if total0 else 0.0
    p11 = n11 / total1 if total1 else 0.0
    pooled = (n01 + n11) / transitions if transitions else 0.0
    ll_ind = (bernoulli_ll(n01, total0, p01) if total0 else 0.0) + (bernoulli_ll(n11, total1, p11) if total1 else 0.0)
    ll_pool = bernoulli_ll(n01 + n11, transitions, pooled) if transitions else 0.0
    lr_ind = max(0.0, -2 * (ll_pool - ll_ind))
    lr_cc = lr_uc + lr_ind
    return CoverageBacktest(n, x, n * p, lr_uc, _chi2_sf_1(lr_uc),
                            lr_ind, _chi2_sf_1(lr_ind), lr_cc, _chi2_sf_2(lr_cc))


@dataclass(frozen=True, slots=True)
class KellySizing:
    win_probability: float
    win_loss_ratio: float
    raw_kelly_fraction: float
    applied_fraction: float
    risk_capped: bool


def fractional_kelly(win_probability: float, average_win: float, average_loss: float,
                     fraction: float = 0.25, max_fraction: float = 0.01) -> KellySizing:
    """Capped fractional Kelly estimate from win probability and payoff ratio.

    This is highly estimation-sensitive. It is a sizing diagnostic, not an
    execution permission. A zero/negative edge produces zero allocation.
    """
    if not 0 <= win_probability <= 1 or average_win <= 0 or average_loss <= 0:
        raise ValueError("probability must be [0,1] and average win/loss positive")
    if not 0 < fraction <= 1 or not 0 <= max_fraction < 1:
        raise ValueError("fraction must be (0,1] and max_fraction [0,1)")
    b = average_win / average_loss
    raw = win_probability - (1 - win_probability) / b
    applied = min(max_fraction, max(0.0, raw * fraction))
    return KellySizing(win_probability, b, raw, applied, applied < max(0.0, raw * fraction))


@dataclass(frozen=True, slots=True)
class StressResult:
    scenario: str
    portfolio_return: float
    loss_fraction: float


def weighted_stress_scenario(scenario: str, asset_returns: Iterable[float],
                             weights: Iterable[float]) -> StressResult:
    """Apply an explicit scenario shock to portfolio weights; no implicit leverage."""
    shocks, alloc = list(asset_returns), list(weights)
    if not scenario.strip() or not shocks or len(shocks) != len(alloc):
        raise ValueError("scenario and equally sized non-empty shocks/weights required")
    if not all(isfinite(x) for x in shocks + alloc) or any(w < 0 for w in alloc):
        raise ValueError("shocks must be finite and weights finite/nonnegative")
    if sum(alloc) > 1 + 1e-9:
        raise ValueError("long-only weights cannot sum above 1")
    result = sum(r * w for r, w in zip(shocks, alloc))
    return StressResult(scenario, result, max(0.0, -result))
