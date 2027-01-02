"""Triple-barrier outcome labelling for deterministic setup candidates.

Research-only. Labels are not execution instructions or calibrated probabilities.
Uses closed OHLC bars and supplied historical spreads; same-bar TP/SL ambiguity
is resolved conservatively as stop-loss first.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from math import isfinite
from typing import Iterable, Literal

from .contracts import MarketBar, SetupCandidate
from .exit_research import activated_trailing_stop
from .order_simulation import Quote, spread_exceeds


@dataclass(frozen=True, slots=True)
class SpreadObservation:
    timestamp: datetime
    spread: float

    def __post_init__(self) -> None:
        if self.timestamp.tzinfo is None or self.timestamp.utcoffset() != timedelta(0):
            raise ValueError("spread timestamp must be UTC-aware")
        if not isfinite(self.spread) or self.spread < 0:
            raise ValueError("spread must be finite and non-negative")


@dataclass(frozen=True, slots=True)
class TripleBarrierConfig:
    take_profit_r: float = 2.0
    stop_loss_r: float = 1.0
    max_holding_bars: int = 24
    rollover_start_hour_utc: int = 21
    rollover_end_hour_utc: int = 23
    rollover_spread_multiplier: float = 1.5
    fee_rate: float = 0.0
    trailing_distance_r: float | None = None
    trailing_activation_r: float = 1.0
    trailing_step_r: float | None = None
    max_trailing_spread: float | None = None

    def __post_init__(self) -> None:
        if self.trailing_distance_r is not None and (not isfinite(self.trailing_distance_r) or self.trailing_distance_r <= 0):
            raise ValueError("invalid trailing distance")
        if not isfinite(self.trailing_activation_r) or self.trailing_activation_r<0:
            raise ValueError("invalid trailing activation")
        if self.trailing_step_r is not None and (not isfinite(self.trailing_step_r) or self.trailing_step_r<0):
            raise ValueError("invalid trailing step")
        if self.max_trailing_spread is not None and (not isfinite(self.max_trailing_spread) or self.max_trailing_spread<0):
            raise ValueError("invalid trailing spread")
        if not isfinite(self.take_profit_r) or self.take_profit_r <= 0:
            raise ValueError("take_profit_r must be positive")
        if not isfinite(self.stop_loss_r) or self.stop_loss_r <= 0:
            raise ValueError("stop_loss_r must be positive")
        if self.max_holding_bars < 1:
            raise ValueError("max_holding_bars must be >= 1")
        if not (0 <= self.rollover_start_hour_utc < 24 and
                0 <= self.rollover_end_hour_utc < 24 and
                self.rollover_start_hour_utc < self.rollover_end_hour_utc):
            raise ValueError("invalid UTC rollover interval")
        if not isfinite(self.rollover_spread_multiplier) or self.rollover_spread_multiplier < 1:
            raise ValueError("rollover spread multiplier must be >= 1")
        if not isfinite(self.fee_rate) or self.fee_rate < 0:
            raise ValueError("fee_rate must be non-negative")


@dataclass(frozen=True, slots=True)
class TripleBarrierLabel:
    setup_id: str
    instrument: str
    direction: Literal["bullish", "bearish"]
    entry_time: datetime
    exit_time: datetime
    entry_price: float
    exit_price: float
    take_profit_price: float
    stop_loss_price: float
    outcome: Literal["take_profit", "stop_loss", "vertical", "censored"]
    label: int
    net_return: float
    bars_held: int
    entry_spread: float
    exit_spread: float
    rollover_penalty_applied: bool


def _effective_spread(bar: MarketBar, spreads: dict[datetime, float],
                      config: TripleBarrierConfig) -> tuple[float, bool]:
    if bar.timestamp not in spreads:
        raise ValueError(f"missing historical spread for {bar.timestamp.isoformat()}")
    rollover = config.rollover_start_hour_utc <= bar.timestamp.hour < config.rollover_end_hour_utc
    multiplier = config.rollover_spread_multiplier if rollover else 1.0
    return spreads[bar.timestamp] * multiplier, rollover


def triple_barrier_label(
    setup: SetupCandidate,
    bars: Iterable[MarketBar],
    *,
    entry_mid: float,
    entry_spread: float,
    spreads: Iterable[SpreadObservation],
    config: TripleBarrierConfig | None = None,
) -> TripleBarrierLabel:
    """Label from the first closed bar after setup detection.

    entry_spread is the observed entry quote spread. Historical SpreadObservation
    for the entry bar must agree within a tiny relative tolerance; future bars
    use their own timestamped spreads. Longs enter ask/exit bid; shorts enter
    bid/exit ask. Ambiguous OHLC bars resolve stop-first.
    """
    cfg = config or TripleBarrierConfig()
    if not isfinite(entry_mid) or entry_mid <= 0:
        raise ValueError("entry_mid must be positive and finite")
    if not isfinite(entry_spread) or entry_spread < 0:
        raise ValueError("entry_spread must be finite and non-negative")
    spread_map: dict[datetime, float] = {}
    for item in spreads:
        if item.timestamp in spread_map:
            raise ValueError("duplicate spread timestamp")
        spread_map[item.timestamp] = item.spread
    data = list(bars)
    if any(not b.is_closed for b in data):
        raise ValueError("triple-barrier labelling requires closed bars")
    if any((b.instrument, b.venue, b.timeframe) !=
           (setup.instrument, setup.venue, setup.timeframe) for b in data):
        raise ValueError("bars must match setup instrument, venue and timeframe")
    if any(data[i].timestamp >= data[i + 1].timestamp for i in range(len(data) - 1)):
        raise ValueError("bars must be strictly chronological")
    eligible = [b for b in data if b.timestamp > setup.detected_at]
    if not eligible:
        raise ValueError("no post-signal bars available")
    entry_bar = eligible[0]
    if abs(entry_mid - entry_bar.open) > max(1e-12, entry_bar.open * 1e-9):
        raise ValueError("entry midpoint must match next bar open")
    historical_entry_spread, entry_rollover = _effective_spread(entry_bar, spread_map, cfg)
    if abs(historical_entry_spread - entry_spread * (
        cfg.rollover_spread_multiplier if entry_rollover else 1.0
    )) > max(1e-12, historical_entry_spread * 1e-9):
        raise ValueError("entry_spread must match the timestamped historical entry spread")
    direction = 1 if setup.direction == "bullish" else -1
    effective_entry_spread = historical_entry_spread
    entry = entry_mid + direction * effective_entry_spread / 2
    risk = direction * (entry - setup.invalidation_level)
    if risk <= 0:
        raise ValueError("entry and setup invalidation must define positive risk")
    tp = entry + direction * cfg.take_profit_r * risk
    sl = entry - direction * cfg.stop_loss_r * risk
    if min(entry, tp, sl) <= 0 or not all(isfinite(x) for x in (entry, tp, sl)):
        raise ValueError("invalid executable barriers")
    initial_sl = sl
    examined = eligible[:cfg.max_holding_bars]
    outcome = "vertical" if len(examined) == cfg.max_holding_bars else "censored"
    exit_bar = examined[-1]
    exit_spread = 0.0
    exit_price = exit_bar.close
    rollover_applied = entry_rollover
    for bar in examined:
        spread, in_rollover = _effective_spread(bar, spread_map, cfg)
        rollover_applied = rollover_applied or in_rollover
        exit_spread = spread
        half = spread / 2
        executable_high = bar.high - half if direction == 1 else bar.high + half
        executable_low = bar.low - half if direction == 1 else bar.low + half
        executable_open = bar.open - direction * half
        if min(executable_low, executable_open) <= 0:
            raise ValueError("nonpositive executable quote")
        stop_hit = executable_low <= sl if direction == 1 else executable_high >= sl
        target_hit = executable_high >= tp if direction == 1 else executable_low <= tp
        if stop_hit:
            outcome, exit_bar, exit_price = "stop_loss", bar, min(sl, executable_open) if direction == 1 else max(sl, executable_open)
            break
        if target_hit:
            outcome, exit_bar, exit_price = "take_profit", bar, tp
            break
        exit_bar = bar
        exit_price = bar.close - half if direction == 1 else bar.close + half
        # Update only after the completed bar; never retroactively trigger.
        if cfg.trailing_distance_r is not None and (
                cfg.max_trailing_spread is None or not spread_exceeds(
                Quote(bar.timestamp,bar.close-half,bar.close+half), cfg.max_trailing_spread)):
            sl = activated_trailing_stop(entry=entry, initial_stop=initial_sl,
                    previous=sl, mark=exit_price, direction=direction,
                    distance=cfg.trailing_distance_r*risk,
                    activation_distance=cfg.trailing_activation_r*abs(entry-initial_sl),
                    minimum_step=None if cfg.trailing_step_r is None else cfg.trailing_step_r*abs(entry-initial_sl))
    gross = direction * (exit_price - entry) / entry
    net = gross - 2 * cfg.fee_rate
    return TripleBarrierLabel(
        setup_id=setup.setup_id, instrument=setup.instrument, direction=setup.direction,
        entry_time=entry_bar.timestamp, exit_time=exit_bar.timestamp,
        entry_price=entry, exit_price=exit_price, take_profit_price=tp,
        stop_loss_price=initial_sl, outcome=outcome, label=int(outcome == "take_profit" and net > 0),
        net_return=net, bars_held=next(i for i, b in enumerate(examined) if b.timestamp == exit_bar.timestamp) + 1,
        entry_spread=effective_entry_spread, exit_spread=exit_spread,
        rollover_penalty_applied=rollover_applied,
    )
