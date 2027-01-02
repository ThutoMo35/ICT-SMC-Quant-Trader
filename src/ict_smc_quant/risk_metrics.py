"""Research-grade P&L, risk metrics and cost-aware trade planning.

No order API is exposed. All prices, costs and probabilities are estimates
whose quality depends on the supplied history and instrument contract data.
"""
from __future__ import annotations
from dataclasses import dataclass, fields
from datetime import datetime
from math import sqrt, isfinite
from random import Random
from statistics import mean, pstdev, median
from numbers import Real
from typing import Iterable
from itertools import islice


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
    win_rate: float | None
    gross_pnl: float
    net_pnl: float
    total_costs: float
    profit_factor: float | None
    expectancy: float | None
    average_win: float | None
    average_loss: float | None
    max_drawdown: float | None
    max_drawdown_pct: float | None
    sharpe_per_trade: float | None
    profit_factor_status: str


def validate_starting_equity(value: float) -> None:
    """Require a finite positive numeric baseline, never a bool or string."""
    try:
        valid = isinstance(value, Real) and not isinstance(value, bool) and isfinite(value) and value > 0
    except (TypeError, OverflowError):
        valid = False
    if not valid:
        raise ValueError("starting_equity must be finite and positive")


def _validated_net_values(data):
    """Shared validation: never treat invalid trade costs as zero."""
    try:
        if any(not all(isinstance(v, Real) and not isinstance(v, bool) and isfinite(v)
                       for v in (t.pnl_gross, t.commission, t.swap, t.funding, t.spread_cost, t.slippage))
               for t in data):
            raise ValueError("Trade P&L and cost components must be finite numeric values")
        net = [t.pnl_net for t in data]
        if not all(isfinite(v) for v in net):
            raise ValueError("Non-finite net trade P&L")
        return net
    except (AttributeError, OverflowError, TypeError) as exc:
        raise ValueError("Invalid or non-finite trade inputs") from exc


def performance_metrics(trades: Iterable[ClosedTrade], starting_equity: float) -> PerformanceMetrics:
    validate_starting_equity(starting_equity)
    data = list(trades)
    try:
        net = _validated_net_values(data)
        wins = [x for x in net if x > 0]
        losses = [x for x in net if x < 0]
        gross_profit, gross_loss = sum(wins), abs(sum(losses))
        if not all(isfinite(v) for v in (gross_profit, gross_loss)):
            raise ValueError("Non-finite aggregate trade P&L")
        equity = peak = float(starting_equity)
        max_dd = max_dd_pct = 0.0
        for pnl in net:
            equity += pnl
            if not isfinite(equity):
                raise ValueError("Non-finite equity path")
            peak = max(peak, equity)
            dd = peak - equity
            max_dd = max(max_dd, dd)
            max_dd_pct = max(max_dd_pct, dd / peak)
        sd = pstdev(net) if len(net) > 1 else 0.0
        result = PerformanceMetrics(
            len(data), len(wins), len(losses), len(wins) / len(data) if data else None,
            sum(t.pnl_gross for t in data), sum(net),
            sum(t.pnl_gross - t.pnl_net for t in data),
            gross_profit / gross_loss if gross_loss else None,
            mean(net) if net else None, mean(wins) if wins else None,
            mean(losses) if losses else None, max_dd if data else None,
            max_dd_pct if data else None,
            mean(net) / sd * sqrt(len(net)) if sd > 0 else None,
            "FINITE" if gross_loss else ("NO_LOSSES" if wins else
                ("NO_WINS_OR_LOSSES" if data else "NO_TRADES")),
        )
        if not isfinite(sd) or not all(v is None or isinstance(v, str) or isfinite(v)
                for v in (getattr(result, field.name) for field in fields(result))):
            raise ValueError("Non-finite aggregate performance metrics")
        return result
    except (OverflowError, TypeError) as exc:
        raise ValueError("Invalid or non-finite performance inputs") from exc


def probability_of_ruin(trades: Iterable[ClosedTrade], starting_equity: float,
                        ruin_equity: float, horizon_trades: int = 500,
                        simulations: int = 20000, seed: int = 17) -> float:
    """Bootstrap empirical net trade outcomes; returns probability of crossing barrier.

    Requires same-currency, comparable fixed-size net P&L from representative
    history. IID additive cash bootstrap, not a compounded return model, a
    forecast, or evidence of safety. It does not model changing regimes or
    serial dependence. Up to 20 million sampled path steps, 100,000 inputs.
    """
    validate_starting_equity(starting_equity)
    try:
        barrier_valid = (isinstance(ruin_equity, Real) and not isinstance(ruin_equity, bool)
                         and isfinite(ruin_equity) and 0 <= ruin_equity < starting_equity)
    except (TypeError, OverflowError):
        barrier_valid = False
    if not barrier_valid:
        raise ValueError("require finite starting_equity > ruin_equity >= 0")
    if (type(horizon_trades) is not int or not 1 <= horizon_trades <= 10000
            or type(simulations) is not int or not 1 <= simulations <= 20000
            or horizon_trades * simulations > 20000000
            or type(seed) is not int or not 0 <= seed <= 2**32-1):
        raise ValueError("invalid bootstrap compute budget or seed")
    data = list(islice(iter(trades), 100001))
    if not 1 <= len(data) <= 100000:
        raise ValueError("require 1–100000 net trade observations")
    sample = [float(v) for v in _validated_net_values(data)]
    rng = Random(seed)
    ruined = 0
    for _ in range(simulations):
        equity = float(starting_equity)
        for _ in range(horizon_trades):
            equity += sample[rng.randrange(len(sample))]
            if not isfinite(equity):
                raise ValueError("Non-finite bootstrap equity path")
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
    break_even_stop: float


def build_trade_plan(*, direction: str, entry: float, structural_invalidation: float,
                     atr: float, account_equity: float, risk_fraction: float,
                     target_r: float = 2.0, stop_atr_buffer: float = 0.15,
                     round_trip_cost_per_unit: float = 0.0,
                     break_even_at_r: float = 1.0, trail_activate_at_r: float = 1.5,
                     trail_atr_multiple: float = 1.0) -> TradePlan:
    """Build an advisory, positive-price plan; never an execution instruction.

    Inputs and derived values must be finite and representable. R is the
    initial stop distance plus estimated round-trip cost per unit. Retain
    the existing target-R gross price-distance convention; reward_risk is
    the resulting net reward / cost-inclusive risk. Break-even trigger is
    the favorable activation price, distinct from the cost-aware stop.
    A trigger beyond the target is inactive if the target exits first.
    """
    if direction not in ("long", "short"):
        raise ValueError("direction must be long or short")

    def numeric(name, value, *, allow_zero=False):
        try:
            if not isinstance(value, Real) or isinstance(value, bool):
                raise ValueError
            value = float(value)
            if not isfinite(value) or value < 0 or (not allow_zero and value == 0):
                raise ValueError
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError(f"{name} must be a finite {'nonnegative' if allow_zero else 'positive'} number") from exc
        return value

    entry = numeric("entry", entry)
    structural_invalidation = numeric("structural_invalidation", structural_invalidation)
    atr = numeric("atr", atr)
    account_equity = numeric("account_equity", account_equity)
    risk_fraction = numeric("risk_fraction", risk_fraction)
    target_r = numeric("target_r", target_r)
    stop_atr_buffer = numeric("stop_atr_buffer", stop_atr_buffer, allow_zero=True)
    round_trip_cost_per_unit = numeric("round_trip_cost_per_unit", round_trip_cost_per_unit, allow_zero=True)
    break_even_at_r = numeric("break_even_at_r", break_even_at_r)
    trail_activate_at_r = numeric("trail_activate_at_r", trail_activate_at_r)
    trail_atr_multiple = numeric("trail_atr_multiple", trail_atr_multiple)
    if risk_fraction >= 1:
        raise ValueError("risk_fraction must be below one")
    sign = 1 if direction == "long" else -1
    if (entry - structural_invalidation) * sign <= 0:
        raise ValueError("structural invalidation is on the wrong side of entry")
    raw_stop = numeric("stop_loss", structural_invalidation - sign * atr * stop_atr_buffer)
    if (entry - raw_stop) * sign <= 0:
        raise ValueError("stop_loss is on the wrong side of entry")
    risk_unit = numeric("risk_per_unit", abs(entry - raw_stop) + round_trip_cost_per_unit)
    risk_cash = numeric("risk_amount", account_equity * risk_fraction)
    units = numeric("position_units", risk_cash / risk_unit)

    be_stop = numeric("break_even_stop", entry + sign * round_trip_cost_per_unit)
    be_trigger = numeric("break_even_trigger", entry + sign * (risk_unit * break_even_at_r))
    tp = numeric("take_profit", entry + sign * (risk_unit * target_r))
    activation = numeric("trailing_activation", entry + sign * (risk_unit * trail_activate_at_r))
    trail_distance = numeric("trailing_distance", max(atr * trail_atr_multiple, round_trip_cost_per_unit))
    # Strict direction checks also catch collapsed float increments, and
    # preclude activation before the estimated break-even stop is reached.
    if ((round_trip_cost_per_unit > 0 and (be_stop - entry) * sign <= 0)
            or (be_trigger - be_stop) * sign <= 0
            or (tp - entry) * sign <= 0 or (activation - entry) * sign <= 0):
        raise ValueError("invalid or unrepresentable profit-side price geometry")
    reward = numeric("reward_per_unit", abs(tp - entry) - round_trip_cost_per_unit)
    rr = numeric("reward_risk", reward / risk_unit)
    return TradePlan(direction, entry, raw_stop, tp, risk_unit, reward,
                     rr, be_trigger, activation, trail_distance,
                     risk_cash, units, be_stop)


def pretrade_validation_metrics(result, proposal, target, latest_bar, now):
    """Visible pretrade evidence; metrics are never risk authorization."""
    trace=result.get("trace",{})
    output=dict(status=result.get("status"),reason=trace.get("reason"),
                setup_count=len(trace.get("setup_ids",[])),model_count=trace.get("model_count",0),
                forecast_net_lower_bps=result.get("assessment",{}).get("conservative_net_bps"),
                risk_rejection_reasons=list(result.get("reasons",[])),
                top_down_status=result.get("top_down_gate",result.get("technical",{}).get("top_down",{})).get("status"),
                latest_bar_age_seconds=(now-latest_bar.received_at).total_seconds(),
                planned_gross_reward_r=None,planned_reserve_adjusted_reward_r=None,
                planned_risk_cash=None,execution_authorized=False)
    try:
        values=(proposal.entry,proposal.stop,target,proposal.quantity,proposal.multiplier,proposal.fx_to_account,proposal.cost_and_gap_reserve)
        if not all(isfinite(v) for v in values) or min(values[:-1])<=0 or values[-1]<0:return output
        if proposal.side not in ("buy","sell"):return output
        d=1 if proposal.side=="buy" else -1
        units=proposal.quantity*proposal.multiplier*proposal.fx_to_account
        risk=d*(proposal.entry-proposal.stop)*units;reward=d*(target-proposal.entry)*units
        reserve=proposal.cost_and_gap_reserve
        if risk<=0 or reward<=0 or not all(isfinite(v) for v in (risk,reward,reserve,risk+reserve)):return output
        output.update(planned_gross_reward_r=reward/risk,planned_risk_cash=risk+reserve,
                      planned_reserve_adjusted_reward_r=(reward-reserve)/(risk+reserve))
    except (TypeError,AttributeError,ValueError,OverflowError):pass
    return output


_SIMULATED_METRIC_FIELDS = (
    "accepted_intents", "hypothetical_fills", "cancelled_or_expired",
    "closed_positions", "unresolved_intents", "open_positions", "fill_ratio",
    "win_rate", "profit_factor", "mean_net_pnl", "mean_realized_r",
    "median_simulated_fill_delay_seconds", "mean_simulated_entry_deviation_bps",
    "maximum_observed_simulated_favorable_excursion_r",
    "maximum_observed_simulated_adverse_excursion_r",
)
_SIMULATED_EXIT_STATES = frozenset(("stop_exit", "target_exit", "time_exit"))


def _simulated_unavailable(reason):
    # No partially counted history is reported as a valid zero or result.
    return dict.fromkeys(_SIMULATED_METRIC_FIELDS, None) | dict(
        mode="hypothetical_quote_simulation", status="invalid_event_history",
        reason=reason, duplicate_event_count=None, profit_factor_status="INVALID_HISTORY",
        actual_broker_latency_ms=None, actual_broker_slippage_bps=None,
        actual_fill_ratio=None, maximum_favorable_excursion=None,
        maximum_adverse_excursion=None, brier_score=None,
        expected_calibration_error=None, execution_authorized=False,
    )


def _event_number(value, *, positive=False, nonnegative=False):
    if isinstance(value, bool) or not isinstance(value, Real):
        return False
    return (isfinite(value) and (not positive or value > 0)
            and (not nonnegative or value >= 0))


def _event_payload_valid(event):
    """Full-fill simulator's state-specific payload, not broker deal history."""
    from .execution_engine import Event

    if (type(event) is not Event or not isinstance(event.order_id, str)
            or not event.order_id.strip() or not isinstance(event.state, str)
            or not isinstance(event.at, datetime) or event.at.utcoffset() is None
            or type(event.reasons) is not tuple
            or not all(isinstance(r, str) for r in event.reasons)):
        return False
    fields = {
        "price": event.price, "net_pnl": event.net_pnl,
        "requested_entry": event.requested_entry, "side": event.side,
        "entry_risk_cash": event.entry_risk_cash,
        "favorable_excursion_r": event.favorable_excursion_r,
        "adverse_excursion_r": event.adverse_excursion_r,
    }
    state = event.state
    if state == "pending":
        allowed = ("requested_entry", "side")
        valid = (_event_number(event.requested_entry, positive=True)
                 and event.side in ("buy", "sell"))
    elif state == "hypothetical_fill":
        allowed = ("price", "entry_risk_cash")
        valid = (_event_number(event.price, positive=True)
                 and _event_number(event.entry_risk_cash, positive=True))
    elif state in ("cancelled", "expired"):
        allowed = ()
        valid = True
    elif state == "stop_updated":
        allowed = ("price",)
        valid = _event_number(event.price, positive=True)
    elif state in _SIMULATED_EXIT_STATES:
        allowed = ("price", "net_pnl", "favorable_excursion_r", "adverse_excursion_r")
        valid = (_event_number(event.price, positive=True)
                 and _event_number(event.net_pnl)
                 and all(v is None or _event_number(v, nonnegative=True)
                         for v in (event.favorable_excursion_r, event.adverse_excursion_r)))
    else:
        return False
    return valid and all(value is None for name, value in fields.items()
                         if name not in allowed)


def simulated_trade_validation_metrics(events):
    """Validate full-fill simulated lifecycles before publishing metrics.

    Exact duplicate events are idempotent, including replay after closure.
    Conflicts, missing predecessors, impossible chronology and invalid
    numeric values make the diagnostic unavailable as a whole. This
    never mutates execution state or attributes broker fills.
    """
    pending = {}
    fills = {}
    exits = {}
    cancelled = set()
    last = {}
    seen = {}
    duplicate_count = 0
    latencies, deviations, r_values, pnl, favorable, adverse = [], [], [], [], [], []
    try:
        for e in events:
            if not _event_payload_valid(e):
                return _simulated_unavailable("invalid_event_payload")
            oid, state = e.order_id, e.state
            key = (oid, state, e.at)
            if key in seen:
                if seen[key] != e:
                    return _simulated_unavailable("conflicting_event")
                duplicate_count += 1
                continue
            prior = last.get(oid)
            if state == "pending":
                if prior is not None:
                    return _simulated_unavailable("invalid_lifecycle")
                pending[oid] = e
            else:
                if prior is None:
                    return _simulated_unavailable("missing_predecessor")
                # Explicit cancellation may legally be at submission time.
                if e.at < prior.at or (e.at == prior.at and state != "cancelled"):
                    return _simulated_unavailable("invalid_chronology")
                if prior.state == "pending" and state in ("cancelled", "expired"):
                    cancelled.add(oid)
                elif prior.state == "pending" and state == "hypothetical_fill":
                    fills[oid] = e
                    p = pending[oid]
                    latencies.append((e.at - p.at).total_seconds())
                    reference = float(p.requested_entry)
                    deviations.append((1 if p.side == "buy" else -1)
                                      * (float(e.price) - reference) / reference * 10000)
                elif prior.state in ("hypothetical_fill", "stop_updated") and state == "stop_updated":
                    pass
                elif prior.state in ("hypothetical_fill", "stop_updated") and state in _SIMULATED_EXIT_STATES:
                    exits[oid] = e
                    pnl.append(float(e.net_pnl))
                    r_values.append(float(e.net_pnl) / float(fills[oid].entry_risk_cash))
                    if e.favorable_excursion_r is not None:
                        favorable.append(float(e.favorable_excursion_r))
                    if e.adverse_excursion_r is not None:
                        adverse.append(float(e.adverse_excursion_r))
                else:
                    return _simulated_unavailable("invalid_lifecycle")
            seen[key] = e
            last[oid] = e

        if not all(isfinite(v) for sample in (latencies, deviations, r_values, pnl, favorable, adverse)
                   for v in sample):
            return _simulated_unavailable("nonfinite_metrics")
        wins = [x for x in pnl if x > 0]
        losses = [-x for x in pnl if x < 0]
        gross_profit, gross_loss = sum(wins), sum(losses)
        if not all(isfinite(v) for v in (gross_profit, gross_loss)):
            return _simulated_unavailable("nonfinite_metrics")
        metrics = dict(
            accepted_intents=len(pending), hypothetical_fills=len(fills),
            cancelled_or_expired=len(cancelled), closed_positions=len(exits),
            unresolved_intents=len(set(pending) - set(fills) - cancelled),
            open_positions=len(set(fills) - set(exits)),
            fill_ratio=len(fills) / len(pending) if pending else None,
            win_rate=len(wins) / len(pnl) if pnl else None,
            profit_factor=gross_profit / gross_loss if losses else None,
            mean_net_pnl=mean(pnl) if pnl else None,
            mean_realized_r=mean(r_values) if r_values else None,
            median_simulated_fill_delay_seconds=median(latencies) if latencies else None,
            mean_simulated_entry_deviation_bps=mean(deviations) if deviations else None,
            maximum_observed_simulated_favorable_excursion_r=max(favorable) if favorable else None,
            maximum_observed_simulated_adverse_excursion_r=max(adverse) if adverse else None,
        )
        if not all(v is None or isfinite(v) for v in metrics.values()):
            return _simulated_unavailable("nonfinite_metrics")
    except (AttributeError, TypeError, ValueError, ArithmeticError):
        return _simulated_unavailable("invalid_or_unrepresentable_event")

    result = _simulated_unavailable(None)
    result.update(metrics, status="validated", duplicate_event_count=duplicate_count,
                  profit_factor_status="FINITE" if losses else ("NO_LOSSES" if wins else
                      ("NO_WINS_OR_LOSSES" if pnl else "NO_TRADES")))
    return result
