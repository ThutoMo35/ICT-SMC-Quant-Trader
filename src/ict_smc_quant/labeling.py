"""Triple-barrier outcome labelling for deterministic setup candidates.

Research-only. Labels are not execution instructions or calibrated probabilities.
Uses closed OHLC bars and supplied historical spreads; same-bar TP/SL ambiguity
is resolved conservatively as stop-loss first.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from math import isfinite
from typing import Iterable, Literal

from .contracts import MarketBar, SetupCandidate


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

    def __post_init__(self) -> None:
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
    outcome: Literal["take_profit", "stop_loss", "vertical"]
    label: int
    net_return: float
    bars_held: int
    entry_spread: float
    exit_spread: float
    rollover_penalty_applied: bool


def _effective_spread(bar: MarketBar, spreads: dict[datetime, float],
                      config: TripleBarrierConfig) -> tuple[float, bool]:
    spread = spreads.get(bar.timestamp)
    if spread is None:
        raise ValueError(f"missing historical spread for {bar.timestamp.isoformat()}")
    rollover = config.rollover_start_hour_utc <= bar.timestamp.hour < config.rollover_end_hour_utc
    return spread * (config.rollover_spread_multiplier if rollover else 1.0), rollover


def triple_barrier_label(
    setup: SetupCandidate,
    bars: Iterable[MarketBar],
    *,
    entry_mid: float,
    entry_spread: float,
    spreads: Iterable[SpreadObservation],
    config: TripleBarrierConfig | None = None,
) -> TripleBarrierLabel:
    """Label one candidate from the first bar after its detection timestamp.

    Entry is assumed at the next eligible bar open, adjusted by half the
    entry spread. Future long exits execute against bid; short exits against
    ask. The input spread observations must be historical and timestamped
    for every examined bar. A bar touching both barriers is stop-first.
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
    direction = 1 if setup.direction == "bullish" else -1
    entry_spread_eff, entry_rollover = _effective_spread(entry_bar, spread_map, cfg)
    # If entry_spread is explicitly supplied, it is the observed entry quote;
    # apply the rollover multiplier consistently to that quote.
    rollover = cfg.rollover_start_hour_utc <= entry_bar.timestamp.hour < cfg.rollover_end_hour_utc
    effective_entry_spread = entry_spread * (
        cfg.rollover_spread_multiplier if rollover else 1.0
    )
    entry = entry_mid + direction * effective_entry_spread / 2
    risk = abs(entry - setup.invalidation_level)
    if risk <= 0:
        raise ValueError("entry and setup invalidation must define positive risk")
    tp = entry + direction * cfg.take_profit_r * risk
    sl = entry - direction * cfg.stop_loss_r * risk
    examined = eligible[:cfg.max_holding_bars]
    outcome = "vertical"
    exit_bar = examined[-1]
    exit_spread = 0.0
    exit_price = exit_bar.close
    exit_rollover = False
    for bar in examined:
        spread, in_rollover = _effective_spread(bar, spread_map, cfg)
        exit_spread = spread
        exit_rollover = exit_rollover or in_rollover
        half = spread / 2
        # Executable-side extrema: long closes sell at bid; short closes buy at ask.
        executable_high = bar.high - half if direction == 1 else bar.high + half
        executable_low = bar.low - half if direction == 1 else bar.low + half
        stop_hit = executable_low <= sl if direction == 1 else executable_high >= sl
        target_hit = executable_high >= tp if direction == 1 else executable_low <= tp
        if stop_hit:
            outcome, exit_bar, exit_price = "stop_loss", bar, sl
            break
        if target_hit:
            outcome, exit_bar, exit_price = "take_profit", bar, tp
            break
        exit_bar = bar
        exit_price = bar.close - half if direction == 1 else bar.close + half
    else:
        outcome = "vertical"
    gross = direction * (exit_price - entry) / entry
    net = gross - 2 * cfg.fee_rate
    label = 1 if outcome == "take_profit" and net > 0 else 0
    return TripleBarrierLabel(
        setup_id=setup.setup_id, instrument=setup.instrument, direction=setup.direction,
        entry_time=entry_bar.timestamp, exit_time=exit_bar.timestamp,
        entry_price=entry, exit_price=exit_price, take_profit_price=tp,
        stop_loss_price=sl, outcome=outcome, label=label, net_return=net,
        bars_held=examined.index(exit_bar) + 1, entry_spread=effective_entry_spread,
        exit_spread=exit_spread,
        rollover_penalty_applied=entry_rollover or exit_rollover,
    )
