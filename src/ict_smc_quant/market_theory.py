"""Research-only retail behaviour and institutional microstructure models.

These are empirical diagnostics and model estimates, not universal laws or
standalone trade signals. No broker, account, position or order APIs exist here.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import isfinite, sqrt
from statistics import mean
from typing import Sequence


@dataclass(frozen=True, slots=True)
class RetailDisposition:
    closed_trades: int
    profitable_trades: int
    losing_trades: int
    proportion_gains_realized: float | None
    proportion_losses_realized: float | None
    disposition_spread: float | None
    interpretation: str


@dataclass(frozen=True, slots=True)
class OrderFlowDiagnostics:
    observations: int
    signed_volume: float
    total_volume: float
    normalized_imbalance: float
    kyle_lambda: float | None
    kyle_r_squared: float | None
    price_impact_status: str


@dataclass(frozen=True, slots=True)
class LiquidityDiagnostics:
    observations: int
    mean_amihud_illiquidity: float | None
    median_amihud_illiquidity: float | None
    zero_volume_observations: int
    status: str


@dataclass(frozen=True, slots=True)
class SquareRootImpact:
    order_notional: float
    average_daily_notional: float
    volatility: float
    participation_fraction: float
    impact_fraction: float
    coefficient: float
    calibration_status: str


@dataclass(frozen=True, slots=True)
class ExecutionSchedule:
    slices: tuple[float, ...]
    total_quantity: float
    horizon: int
    risk_aversion: float
    temporary_impact: float
    permanent_impact: float
    schedule_type: str
    note: str


def _finite(values: Sequence[float], name: str) -> None:
    if not values or any(not isfinite(float(x)) for x in values):
        raise ValueError(f"{name} must be non-empty and finite")


def retail_disposition(entry_prices: Sequence[float],
                       exit_prices: Sequence[float]) -> RetailDisposition:
    """Estimate the disposition effect from completed retail trade decisions.

    PGR = gains realized / (gains realized + gains still held) cannot be
    inferred from closed trades alone. Therefore this function uses a closed-
    trade proxy only and explicitly does not pretend it is canonical PGR/PLR.
    """
    if len(entry_prices) != len(exit_prices) or not entry_prices:
        raise ValueError("aligned non-empty entry and exit prices required")
    _finite(entry_prices, "entry_prices")
    _finite(exit_prices, "exit_prices")
    if any(x <= 0 for x in (*entry_prices, *exit_prices)):
        raise ValueError("prices must be positive")
    returns = [(x / e) - 1.0 for e, x in zip(entry_prices, exit_prices)]
    gains = [x for x in returns if x > 0]
    losses = [x for x in returns if x < 0]
    n = len(returns)
    gain_rate = len(gains) / n if n else None
    loss_rate = len(losses) / n if n else None
    spread = gain_rate - loss_rate if gain_rate is not None else None
    return RetailDisposition(
        n, len(gains), len(losses), gain_rate, loss_rate, spread,
        "closed_trade_gain_loss_mix_only_not_canonical_disposition_effect"
    )


def order_flow_diagnostics(price_changes: Sequence[float],
                           signed_volumes: Sequence[float]) -> OrderFlowDiagnostics:
    """Estimate Kyle-style lambda from Δprice = alpha + lambda*signed volume.

    Signed volume must be buyer-initiated positive and seller-initiated
    negative, measured consistently. This simple OLS estimate is not causal.
    """
    if len(price_changes) != len(signed_volumes) or len(price_changes) < 3:
        raise ValueError("at least three aligned price-change/order-flow observations required")
    _finite(price_changes, "price_changes")
    _finite(signed_volumes, "signed_volumes")
    total = sum(abs(x) for x in signed_volumes)
    imbalance = sum(signed_volumes) / total if total else 0.0
    mx, my = mean(signed_volumes), mean(price_changes)
    dx = [x - mx for x in signed_volumes]
    dy = [y - my for y in price_changes]
    sxx = sum(x*x for x in dx)
    if sxx <= 1e-18:
        return OrderFlowDiagnostics(len(dx), sum(signed_volumes), total,
                                    imbalance, None, None, "undefined_constant_order_flow")
    slope = sum(x*y for x, y in zip(dx, dy)) / sxx
    intercept = my - slope * mx
    residual = sum((y - (intercept + slope*x))**2
                   for x, y in zip(signed_volumes, price_changes))
    total_var = sum(y*y for y in dy)
    r2 = 1.0 - residual / total_var if total_var > 1e-18 else None
    return OrderFlowDiagnostics(len(dx), sum(signed_volumes), total,
                                imbalance, slope, r2, "ols_association_not_causal")


def liquidity_diagnostics(returns: Sequence[float],
                          dollar_volumes: Sequence[float]) -> LiquidityDiagnostics:
    """Amihud (2002) |return| / dollar-volume illiquidity proxy."""
    if len(returns) != len(dollar_volumes) or not returns:
        raise ValueError("aligned non-empty returns and dollar_volumes required")
    _finite(returns, "returns")
    _finite(dollar_volumes, "dollar_volumes")
    if any(x < 0 for x in dollar_volumes):
        raise ValueError("dollar volumes cannot be negative")
    valid = [abs(r) / v for r, v in zip(returns, dollar_volumes) if v > 0]
    zeros = sum(v == 0 for v in dollar_volumes)
    if not valid:
        return LiquidityDiagnostics(len(returns), None, None, zeros, "undefined_no_positive_volume")
    ordered = sorted(valid)
    mid = len(ordered) // 2
    med = ordered[mid] if len(ordered) % 2 else (ordered[mid-1] + ordered[mid]) / 2
    return LiquidityDiagnostics(len(returns), mean(valid), med, zeros,
                                "amihud_proxy_excludes_zero_volume_rows")


def square_root_market_impact(*, order_notional: float,
                              average_daily_notional: float,
                              volatility: float,
                              coefficient: float) -> SquareRootImpact:
    """Empirical square-root impact hypothesis: Y*sigma*sqrt(Q/V).

    The coefficient Y must be calibrated on the relevant venue/instrument/
    execution horizon. This is not a universal constant or guaranteed bound.
    """
    vals = (order_notional, average_daily_notional, volatility, coefficient)
    if not all(isfinite(x) for x in vals) or order_notional <= 0 or average_daily_notional <= 0 or volatility < 0 or coefficient < 0:
        raise ValueError("notionals must be positive; volatility and coefficient non-negative")
    participation = order_notional / average_daily_notional
    impact = coefficient * volatility * sqrt(participation)
    return SquareRootImpact(order_notional, average_daily_notional, volatility,
                            participation, impact, coefficient,
                            "uncalibrated_assumption" if coefficient == 0 else "user_supplied_calibration")


def almgren_chriss_schedule(*, quantity: float, horizon: int,
                            risk_aversion: float = 0.0,
                            temporary_impact: float = 1.0,
                            permanent_impact: float = 0.0) -> ExecutionSchedule:
    """Produce a transparent baseline execution schedule.

    Zero risk aversion yields an even schedule. Positive risk aversion is
    represented by a conservative front-loaded exponential urgency profile;
    this is a simplified schedule, not the full calibrated AC optimizer.
    """
    vals = (quantity, risk_aversion, temporary_impact, permanent_impact)
    if not all(isfinite(x) for x in vals) or quantity <= 0 or horizon < 1 or risk_aversion < 0 or temporary_impact <= 0 or permanent_impact < 0:
        raise ValueError("invalid quantity, horizon or impact parameters")
    if risk_aversion == 0:
        weights = [1.0] * horizon
        kind = "even_schedule_zero_risk_aversion"
    else:
        weights = [__import__("math").exp(-risk_aversion * i / horizon)
                   for i in range(horizon)]
        kind = "front_loaded_urgency_approximation"
    scale = quantity / sum(weights)
    slices = tuple(w * scale for w in weights)
    return ExecutionSchedule(slices, sum(slices), horizon, risk_aversion,
                             temporary_impact, permanent_impact, kind,
                             "Simplified research schedule; calibrate volatility, spread, impact and venue constraints before any execution use.")


def theory_catalogue() -> dict[str, list[dict[str, str]]]:
    """System-wide map of model families and their intended role."""
    return {
        "retail": [
            {"name": "Prospect theory", "class": "behavioral_economic_theory", "role": "reference-dependent gain/loss framing; hypothesis only"},
            {"name": "Disposition effect", "class": "empirical_behavioral_effect", "role": "measure gain/loss realization only with held-position denominators"},
            {"name": "Overconfidence and excessive trading", "class": "behavioral_hypothesis", "role": "test turnover and forecast calibration; do not infer psychology from price alone"},
            {"name": "Herding / attention effects", "class": "empirical_hypothesis", "role": "requires participant-level or defensible attention/order-flow data"},
        ],
        "institutional": [
            {"name": "Kyle lambda", "class": "market_microstructure_model", "role": "estimate price response to signed order flow"},
            {"name": "Amihud illiquidity", "class": "empirical_liquidity_measure", "role": "proxy price impact per dollar traded"},
            {"name": "Almgren-Chriss", "class": "optimal_execution_framework", "role": "trade off execution impact and inventory risk"},
            {"name": "Square-root market impact", "class": "empirical_market_impact_law", "role": "estimate metaorder impact after venue-specific calibration"},
            {"name": "Market microstructure invariance", "class": "empirical_scaling_hypothesis", "role": "cross-asset scaling diagnostics; not universal law"},
            {"name": "Adverse selection / Glosten-Milgrom", "class": "market_microstructure_model", "role": "spread and informed-flow decomposition where quote/trade data exists"},
            {"name": "Order-book imbalance / microprice", "class": "microstructure_feature", "role": "short-horizon liquidity pressure when depth data exists"},
        ],
        "shared_quantitative": [
            {"name": "Efficient market hypothesis", "class": "economic_hypothesis", "role": "benchmark for incremental predictive value"},
            {"name": "Random walk / martingale benchmarks", "class": "statistical_null", "role": "baseline forecasts and forecast skill tests"},
            {"name": "Bayes decision theory", "class": "decision_framework", "role": "combine calibrated probabilities with payoff and cost"},
            {"name": "Kelly criterion", "class": "position_sizing_theory", "role": "research-only sizing benchmark; hard risk governor remains authoritative"},
            {"name": "CAPM / factor models", "class": "asset_pricing_models", "role": "factor exposure and attribution diagnostics"},
            {"name": "Mean-variance / risk parity", "class": "portfolio_theory", "role": "portfolio allocation diagnostics under estimation-risk controls"},
            {"name": "GARCH / EWMA volatility", "class": "volatility_models", "role": "conditional volatility forecasts and regime-aware risk estimates"},
            {"name": "Extreme value theory", "class": "tail_risk_statistics", "role": "tail-loss modelling subject to sample adequacy"},
            {"name": "Multiple-testing / false-discovery control", "class": "statistical_inference", "role": "control false discoveries across large strategy/pair searches"},
        ],
    }
