"""Research-grade P&L, risk metrics and cost-aware trade planning.

No order API is exposed. All prices, costs and probabilities are estimates
whose quality depends on the supplied history and instrument contract data.
"""
from __future__ import annotations
from dataclasses import dataclass
from math import sqrt, isfinite
from random import Random
from statistics import mean, pstdev
from typing import Iterable


@dataclass(frozen=True, slots=True)
class ClosedTrade:
    pnl_gross: float
    commission: float = 0.0
    swap: float = 0.0
    funding: float = 0.0
    spread_cost: float = 0.0
    slippage: float = 0.0
    strategy_id: str = "unattributed"
    account_id: str = "unknown"

    @property
    def pnl_net(self) -> float:
        return self.pnl_gross - self.commission - self.swap - self.funding - self.spread_cost - self.slippage


@dataclass(frozen=True, slots=True)
class PerformanceMetrics:
    trade_count: int
    wins: int
    losses: int
    win_rate: float
    gross_pnl: float
    net_pnl: float
    total_costs: float
    profit_factor: float | None
    expectancy: float
    average_win: float
    average_loss: float
    max_drawdown: float
    max_drawdown_pct: float
    sharpe_per_trade: float | None


def performance_metrics(trades: Iterable[ClosedTrade], starting_equity: float) -> PerformanceMetrics:
    if not isfinite(starting_equity) or starting_equity <= 0:
        raise ValueError("starting_equity must be positive")
    data = list(trades)
    net = [t.pnl_net for t in data]
    if any(not isfinite(x) for t in data for x in (t.pnl_gross,t.commission,t.swap,t.funding,t.spread_cost,t.slippage,t.pnl_net)):
        raise ValueError("nonfinite trade data")
    wins = [x for x in net if x > 0]
    losses = [x for x in net if x < 0]
    gross_profit, gross_loss = sum(wins), abs(sum(losses))
    equity = peak = starting_equity
    max_dd = max_dd_pct = 0.0
    for pnl in net:
        equity += pnl
        peak = max(peak, equity)
        dd = peak - equity
        max_dd = max(max_dd, dd)
        if peak > 0:
            max_dd_pct = max(max_dd_pct, dd / peak)
    sd = pstdev(net) if len(net) > 1 else 0.0
    return PerformanceMetrics(
        len(data), len(wins), len(losses), len(wins) / len(data) if data else 0.0,
        sum(t.pnl_gross for t in data), sum(net),
        sum(t.pnl_gross - t.pnl_net for t in data),
        gross_profit / gross_loss if gross_loss else (float("inf") if gross_profit else None),
        mean(net) if net else 0.0, mean(wins) if wins else 0.0,
        mean(losses) if losses else 0.0, max_dd, max_dd_pct,
        (mean(net) / sd * sqrt(len(net))) if sd > 0 else None,
    )


def probability_of_ruin(trades: Iterable[ClosedTrade], starting_equity: float,
                        ruin_equity: float, horizon_trades: int = 500,
                        simulations: int = 20000, seed: int = 17) -> float:
    """Bootstrap empirical net trade outcomes; returns probability of crossing barrier.

    Requires a representative, sufficiently large, stationary-ish history.
    It is not a forecast and does not model changing regimes or serial dependence.
    """
    sample = [t.pnl_net for t in trades]
    if not all(isfinite(x) for x in [starting_equity, ruin_equity, *sample]) or starting_equity <= ruin_equity or ruin_equity < 0:
        raise ValueError("require starting_equity > ruin_equity >= 0")
    if not sample or horizon_trades < 1 or simulations < 1:
        raise ValueError("history, horizon_trades and simulations must be positive")
    rng = Random(seed)
    ruined = 0
    for _ in range(simulations):
        equity = starting_equity
        for _ in range(horizon_trades):
            equity += sample[rng.randrange(len(sample))]
            if equity <= ruin_equity:
                ruined += 1
                break
    return ruined / simulations


@dataclass(frozen=True, slots=True)
class TradePlan:
    direction: str
    entry: float
    stop_loss: float
    take_profit: float
    risk_per_unit: float
    reward_per_unit: float
    reward_risk: float
    break_even_trigger: float
    trailing_activation: float
    trailing_distance: float
    risk_amount: float
    position_units: float


def build_trade_plan(*, direction: str, entry: float, structural_invalidation: float,
                     atr: float, account_equity: float, risk_fraction: float,
                     target_r: float = 2.0, stop_atr_buffer: float = 0.15,
                     round_trip_cost_per_unit: float = 0.0,
                     break_even_at_r: float = 1.0, trail_activate_at_r: float = 1.5,
                     trail_atr_multiple: float = 1.0) -> TradePlan:
    """Build a candidate plan from structural invalidation; never a live instruction."""
    if not all(isfinite(x) for x in (entry,structural_invalidation,atr,account_equity,risk_fraction,target_r,stop_atr_buffer,round_trip_cost_per_unit,break_even_at_r,trail_activate_at_r,trail_atr_multiple)) or min(break_even_at_r,trail_activate_at_r,trail_atr_multiple)<=0:
        raise ValueError("invalid numeric parameters")
    if direction not in ("long", "short"):
        raise ValueError("direction must be long or short")
    if min(entry, structural_invalidation, atr, account_equity, risk_fraction, target_r) <= 0:
        raise ValueError("prices, ATR, equity, risk_fraction and target_r must be positive")
    if risk_fraction >= 1 or round_trip_cost_per_unit < 0 or stop_atr_buffer < 0:
        raise ValueError("invalid risk or cost parameters")
    sign = 1 if direction == "long" else -1
    raw_stop = structural_invalidation - sign * atr * stop_atr_buffer
    if raw_stop <= 0 or (entry - structural_invalidation) * sign <= 0 or (entry - raw_stop) * sign <= 0:
        raise ValueError("structural invalidation is on the wrong side of entry")
    risk_unit = abs(entry - raw_stop) + round_trip_cost_per_unit
    risk_cash = account_equity * risk_fraction
    units = risk_cash / risk_unit
    # Cost-aware break-even includes estimated round-trip costs.
    be = entry + sign * round_trip_cost_per_unit
    tp = entry + sign * (risk_unit * target_r + round_trip_cost_per_unit)
    activation = entry + sign * (risk_unit * trail_activate_at_r)
    trail_distance = max(atr * trail_atr_multiple, round_trip_cost_per_unit)
    if min(tp,be,activation)<=0 or not all(isfinite(x) for x in (tp,be,activation,units,risk_cash,risk_unit,trail_distance)):
        raise ValueError("invalid derived plan")
    reward = abs(tp - entry) - round_trip_cost_per_unit
    return TradePlan(direction, entry, raw_stop, tp, risk_unit, reward,
                     reward / risk_unit, be, activation, trail_distance,
                     risk_cash, units)
