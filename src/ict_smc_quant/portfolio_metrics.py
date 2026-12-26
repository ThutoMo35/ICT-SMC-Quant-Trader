"""Portfolio-level performance and exposure analytics (research-only).

This module consumes timestamp-aligned account snapshots. It does not read
broker credentials, connect to terminals, create orders, or alter risk policy.
Portfolio aggregation is intentionally limited to one reporting currency;
FX conversion must be explicit and timestamped before aggregation.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime
from math import isfinite, sqrt
from statistics import mean, stdev
from typing import Iterable


def _utc(value: datetime, name: str) -> None:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{name} must be timezone-aware")
    if value.utcoffset().total_seconds() != 0:
        raise ValueError(f"{name} must be UTC")


def _finite(value: float, name: str, *, minimum: float | None = None) -> float:
    result = float(value)
    if not isfinite(result) or (minimum is not None and result < minimum):
        raise ValueError(f"{name} must be finite" + (f" and >= {minimum}" if minimum is not None else ""))
    return result


@dataclass(frozen=True, slots=True)
class PortfolioEquityPoint:
    observed_at_utc: datetime
    equity: float

    def __post_init__(self) -> None:
        _utc(self.observed_at_utc, "observed_at_utc")
        _finite(self.equity, "equity", minimum=0.000000001)


@dataclass(frozen=True, slots=True)
class PortfolioMetrics:
    observations: int
    start_equity: float
    end_equity: float
    net_profit: float
    total_return: float
    cagr: float | None
    annualized_volatility: float | None
    sharpe_ratio: float | None
    sortino_ratio: float | None
    max_drawdown: float
    max_drawdown_pct: float
    calmar_ratio: float | None
    ulcer_index: float
    positive_periods: int
    negative_periods: int


@dataclass(frozen=True, slots=True)
class AccountPortfolioSnapshot:
    """One account's synchronized valuation and exposure at a UTC instant.

    instrument_exposure and strategy_exposure contain non-negative reporting-
    currency notionals. net_exposure is signed; gross_exposure is non-negative.
    Empty attribution tuples mean unavailable, not zero exposure.
    """
    observed_at_utc: datetime
    account_id: str
    currency: str
    equity: float
    balance: float
    margin_used: float
    free_margin: float
    gross_exposure: float
    net_exposure: float
    open_risk: float
    instrument_exposure: tuple[tuple[str, float], ...] = ()
    strategy_exposure: tuple[tuple[str, float], ...] = ()

    def __post_init__(self) -> None:
        _utc(self.observed_at_utc, "observed_at_utc")
        if not self.account_id.strip() or not self.currency.strip():
            raise ValueError("account_id and currency are required")
        for name in ("equity", "balance", "margin_used", "free_margin", "gross_exposure", "open_risk"):
            _finite(getattr(self, name), name, minimum=0.0)
        _finite(self.net_exposure, "net_exposure")
        for field_name in ("instrument_exposure", "strategy_exposure"):
            pairs = getattr(self, field_name)
            names = [name for name, _ in pairs]
            if len(names) != len(set(names)) or any(not name.strip() for name in names):
                raise ValueError(f"{field_name} labels must be non-empty and unique")
            for _, amount in pairs:
                _finite(amount, field_name, minimum=0.0)


@dataclass(frozen=True, slots=True)
class PortfolioExposureMetrics:
    observed_at_utc: datetime
    currency: str
    account_count: int
    total_equity: float
    total_balance: float
    gross_exposure: float
    net_exposure: float
    gross_leverage: float
    net_leverage: float
    margin_used: float
    free_margin: float
    margin_utilization: float
    open_risk: float
    open_risk_pct_equity: float
    account_equity_hhi: float
    instrument_exposure_hhi: float | None
    strategy_exposure_hhi: float | None
    instrument_attribution_accounts: int
    strategy_attribution_accounts: int


def _hhi(values: Iterable[float]) -> float | None:
    positive = [float(value) for value in values if value > 0]
    total = sum(positive)
    return sum((value / total) ** 2 for value in positive) if total > 0 else None


def aggregate_exposure(snapshots: Iterable[AccountPortfolioSnapshot]) -> PortfolioExposureMetrics:
    """Aggregate only a same-time, same-currency, duplicate-free account set."""
    rows = list(snapshots)
    if not rows:
        raise ValueError("at least one account snapshot is required")
    timestamps = {row.observed_at_utc for row in rows}
    currencies = {row.currency for row in rows}
    accounts = [row.account_id for row in rows]
    if len(timestamps) != 1:
        raise ValueError("account snapshots must share an identical UTC timestamp")
    if len(currencies) != 1:
        raise ValueError("mixed-currency portfolio aggregation requires explicit FX conversion")
    if len(accounts) != len(set(accounts)):
        raise ValueError("duplicate account snapshot at portfolio timestamp")
    equity = sum(row.equity for row in rows)
    if equity <= 0:
        raise ValueError("portfolio equity must be positive")
    balance = sum(row.balance for row in rows)
    gross = sum(row.gross_exposure for row in rows)
    net = sum(row.net_exposure for row in rows)
    margin = sum(row.margin_used for row in rows)
    free = sum(row.free_margin for row in rows)
    risk = sum(row.open_risk for row in rows)
    instrument: dict[str, float] = {}
    strategy: dict[str, float] = {}
    for row in rows:
        for key, value in row.instrument_exposure:
            instrument[key] = instrument.get(key, 0.0) + value
        for key, value in row.strategy_exposure:
            strategy[key] = strategy.get(key, 0.0) + value
    return PortfolioExposureMetrics(
        observed_at_utc=next(iter(timestamps)), currency=next(iter(currencies)),
        account_count=len(rows), total_equity=equity, total_balance=balance,
        gross_exposure=gross, net_exposure=net,
        gross_leverage=gross / equity, net_leverage=net / equity,
        margin_used=margin, free_margin=free, margin_utilization=margin / equity,
        open_risk=risk, open_risk_pct_equity=risk / equity,
        account_equity_hhi=_hhi(row.equity for row in rows) or 0.0,
        instrument_exposure_hhi=_hhi(instrument.values()),
        strategy_exposure_hhi=_hhi(strategy.values()),
        instrument_attribution_accounts=sum(bool(row.instrument_exposure) for row in rows),
        strategy_attribution_accounts=sum(bool(row.strategy_exposure) for row in rows),
    )


def portfolio_metrics(
    points: Iterable[PortfolioEquityPoint],
    *,
    periods_per_year: int = 252,
    annual_risk_free_rate: float = 0.0,
) -> PortfolioMetrics:
    """Calculate time-series metrics from equally spaced, positive equity marks.

    Returns are simple period returns. The caller must supply equally spaced
    observations and select periods_per_year appropriate to that cadence.
    """
    rows = sorted(points, key=lambda point: point.observed_at_utc)
    if len(rows) < 2:
        raise ValueError("at least two equity observations are required")
    if periods_per_year < 1:
        raise ValueError("periods_per_year must be positive")
    rf = _finite(annual_risk_free_rate, "annual_risk_free_rate")
    if rf <= -1:
        raise ValueError("annual_risk_free_rate must be greater than -1")
    times = [row.observed_at_utc for row in rows]
    if len(times) != len(set(times)):
        raise ValueError("duplicate equity timestamps are not allowed")
    intervals = [(times[i] - times[i - 1]).total_seconds() for i in range(1, len(times))]
    if any(delta <= 0 for delta in intervals):
        raise ValueError("equity timestamps must be strictly increasing")
    # Refuse materially irregular intervals: annualization otherwise misleads.
    if max(intervals) / min(intervals) > 1.01:
        raise ValueError("equity observations must be equally spaced within 1%")
    values = [row.equity for row in rows]
    returns = [values[i] / values[i - 1] - 1.0 for i in range(1, len(values))]
    peak = values[0]
    max_dd = max_dd_pct = 0.0
    squared_drawdowns: list[float] = []
    for value in values:
        peak = max(peak, value)
        drawdown = peak - value
        drawdown_pct = drawdown / peak
        max_dd = max(max_dd, drawdown)
        max_dd_pct = max(max_dd_pct, drawdown_pct)
        squared_drawdowns.append(drawdown_pct ** 2)
    period_rf = (1.0 + rf) ** (1.0 / periods_per_year) - 1.0
    excess = [value - period_rf for value in returns]
    volatility = stdev(returns) if len(returns) > 1 else None
    annual_vol = volatility * sqrt(periods_per_year) if volatility is not None else None
    sharpe = (mean(excess) / volatility * sqrt(periods_per_year)
              if volatility is not None and volatility > 0 else None)
    downside = [min(value, 0.0) ** 2 for value in excess]
    downside_dev = sqrt(sum(downside) / len(downside)) if downside else 0.0
    sortino = mean(excess) / downside_dev * sqrt(periods_per_year) if downside_dev > 0 else None
    elapsed_years = (times[-1] - times[0]).total_seconds() / (365.25 * 86400)
    cagr = ((values[-1] / values[0]) ** (1.0 / elapsed_years) - 1.0) if elapsed_years > 0 else None
    calmar = cagr / max_dd_pct if cagr is not None and max_dd_pct > 0 else None
    return PortfolioMetrics(
        observations=len(rows), start_equity=values[0], end_equity=values[-1],
        net_profit=values[-1] - values[0], total_return=values[-1] / values[0] - 1.0,
        cagr=cagr, annualized_volatility=annual_vol, sharpe_ratio=sharpe,
        sortino_ratio=sortino, max_drawdown=max_dd, max_drawdown_pct=max_dd_pct,
        calmar_ratio=calmar, ulcer_index=sqrt(mean(squared_drawdowns)),
        positive_periods=sum(value > 0 for value in returns),
        negative_periods=sum(value < 0 for value in returns),
    )


def metrics_as_dict(metrics: PortfolioMetrics | PortfolioExposureMetrics) -> dict:
    """Return a JSON-friendly dataclass mapping; timestamps remain ISO-ready datetimes."""
    return asdict(metrics)
