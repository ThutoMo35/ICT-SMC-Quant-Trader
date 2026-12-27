"""Dependency-free statistical forecasting baselines; not trade signals."""
from __future__ import annotations
from datetime import datetime, timezone
from hashlib import sha256
from math import sqrt, isfinite
from statistics import mean
from typing import Iterable
from .contracts import ForecastDirection, ForecastRecord, MarketBar


def _returns(closes: list[float]) -> list[float]:
    return [closes[i] / closes[i - 1] - 1.0 for i in range(1, len(closes)) if closes[i - 1] > 0]


def _quantile(values: list[float], q: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    position = (len(ordered) - 1) * q
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    weight = position - lower
    return ordered[lower] * (1 - weight) + ordered[upper] * weight


def _ewma_volatility(values: list[float], decay: float = 0.94) -> float:
    if not values:
        return 0.0
    variance = values[0] ** 2
    for value in values[1:]:
        variance = decay * variance + (1 - decay) * value ** 2
    return sqrt(max(variance, 0.0))


def forecast_baselines(bars: Iterable[MarketBar], horizon_bars: int = 1,
                       issued_at: datetime | None = None) -> list[ForecastRecord]:
    data = list(bars)
    if not data:
        raise ValueError("at least one bar is required")
    if horizon_bars < 1:
        raise ValueError("horizon_bars must be >= 1")
    if any(not bar.is_closed for bar in data):
        raise ValueError("forecast baselines accept closed bars only")
    if any(data[i].timestamp >= data[i + 1].timestamp for i in range(len(data) - 1)):
        raise ValueError("bars must be strictly chronological")
    if len({(b.instrument, b.venue, b.timeframe) for b in data}) > 1:
        raise ValueError("forecast_baselines accepts one instrument/venue/timeframe series")
    if any(min(bar.open, bar.high, bar.low, bar.close) <= 0 for bar in data):
        raise ValueError("forecast requires positive prices")
    closes = [bar.close for bar in data]
    returns = _returns(closes)
    avg = mean(returns) if returns else 0.0
    ewma = _ewma_volatility(returns)
    lo = _quantile(returns, 0.05) * sqrt(horizon_bars)
    med = _quantile(returns, 0.50) * sqrt(horizon_bars)
    hi = _quantile(returns, 0.95) * sqrt(horizon_bars)
    issued = issued_at or datetime.now(timezone.utc)
    cutoff = data[-1].timestamp
    receipt_cutoff = max(bar.received_at for bar in data)
    if issued.utcoffset() is None or issued.utcoffset().total_seconds() != 0:
        raise ValueError("issued_at must be UTC")
    if receipt_cutoff > issued:
        raise ValueError("an input bar was received after forecast issue time")
    mean_horizon = (1.0 + avg) ** horizon_bars - 1.0
    outputs = []
    for model_name, expected in (("naive_random_walk", 0.0),
                                 ("historical_mean", mean_horizon)):
        direction = (ForecastDirection.BULLISH if expected > 0 else
                     ForecastDirection.BEARISH if expected < 0 else ForecastDirection.NEUTRAL)
        identity = "|".join((data[-1].instrument, data[-1].venue, data[-1].timeframe,
                             str(horizon_bars), cutoff.isoformat(), model_name, "baseline-v1"))
        forecast_id = sha256(identity.encode()).hexdigest()[:32]
        outputs.append(ForecastRecord(
            forecast_id=forecast_id, instrument=data[-1].instrument, venue=data[-1].venue,
            timeframe=data[-1].timeframe, horizon_bars=horizon_bars, issued_at=issued,
            data_cutoff_at=cutoff, data_received_cutoff_at=receipt_cutoff,
            model_name=model_name, model_version="baseline-v1",
            expected_return=expected, volatility_forecast=ewma * sqrt(horizon_bars),
            lower_quantile=lo, median_quantile=med, upper_quantile=hi,
            predicted_direction=direction, confidence=None,
            metadata={"sample_size_returns": len(returns), "quantiles_method": "empirical_linear"},
        ))
    return outputs


def return_diagnostics(bars: Iterable[MarketBar], issued_at: datetime):
    """Advisory OLS lag-one return regression and residual diagnostics.
    No inference of causality or trading authorization; no future labels.
    """
    data = list(bars)
    forecast_baselines(data, issued_at=issued_at)
    r = _returns([b.close for b in data])
    out = dict(ar1_slope=None, ar1_intercept=None, ar1_r2=None,
               ar1_rmse=None, ar1_residual_dw=None, return_acf1=None)
    if len(r) < 21 or not all(isfinite(v) for v in r):
        return out
    x, y = r[:-1], r[1:]
    mx, my = mean(x), mean(y)
    xx = sum((v-mx)**2 for v in x)
    yy = sum((v-my)**2 for v in y)
    if xx <= 1e-24 or yy <= 1e-24:
        return out
    xy = sum((a-mx)*(b-my) for a,b in zip(x,y))
    slope = xy/xx
    intercept = my-slope*mx
    e = [b-intercept-slope*a for a,b in zip(x,y)]
    sse = sum(v*v for v in e)
    center = mean(r)
    denom = sum((v-center)**2 for v in r)
    out.update(ar1_slope=slope, ar1_intercept=intercept,
               ar1_r2=1-sse/yy, ar1_rmse=sqrt(sse/len(e)),
               ar1_residual_dw=sum((b-a)**2 for a,b in zip(e,e[1:]))/sse if sse>1e-24 else None,
               return_acf1=sum((a-center)*(b-center) for a,b in zip(x,y))/denom)
    return out
