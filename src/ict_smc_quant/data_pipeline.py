"""Point-in-time, dependency-free market data and feature engineering primitives.

All functions are research-only. They never connect to a broker or place orders.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from math import isfinite, log, sqrt
from statistics import mean, pstdev
from typing import Iterable, Literal

from .contracts import MarketBar


@dataclass(frozen=True, slots=True)
class PointInTimeBar:
    """A bar plus the instant it became usable by this system."""
    bar: MarketBar
    available_at: datetime

    def __post_init__(self) -> None:
        if self.available_at.tzinfo is None or self.available_at.utcoffset() != timedelta(0):
            raise ValueError("available_at must be UTC-aware")
        if self.available_at < self.bar.received_at:
            raise ValueError("available_at cannot precede received_at")


@dataclass(frozen=True, slots=True)
class FeatureRow:
    instrument: str
    venue: str
    timeframe: str
    event_time: datetime
    available_at: datetime
    schema_version: str
    values: dict[str, float]


def timeframe_seconds(value: str) -> int:
    """Parse common MT5-style timeframes (M1, M5, M15, H1, H4, D1)."""
    text = value.strip().upper()
    if len(text) < 2:
        raise ValueError(f"unsupported timeframe: {value}")
    # MT5-style forms are unit-prefix (M5, H4, D1); also accept 5M/4H.
    if text[0] in {"M", "H", "D", "W"} and text[1:].isdigit():
        unit, amount = text[0], int(text[1:])
    elif text[-1] in {"M", "H", "D", "W"} and text[:-1].isdigit():
        amount, unit = int(text[:-1]), text[-1]
    else:
        raise ValueError(f"unsupported timeframe: {value}")
    factors = {"M": 60, "H": 3600, "D": 86400, "W": 604800}
    if amount < 1 or unit not in factors:
        raise ValueError(f"unsupported timeframe: {value}")
    return amount * factors[unit]


def completed_at(bar: MarketBar) -> datetime:
    return bar.timestamp + timedelta(seconds=timeframe_seconds(bar.timeframe))


def align_higher_timeframe(
    decision_time: datetime,
    higher_timeframe_bars: Iterable[MarketBar],
) -> MarketBar | None:
    """Return latest HTF bar both closed and received by decision_time."""
    if decision_time.tzinfo is None or decision_time.utcoffset() != timedelta(0):
        raise ValueError("decision_time must be UTC-aware")
    eligible = [
        b for b in higher_timeframe_bars
        if b.is_closed and completed_at(b) <= decision_time and b.received_at <= decision_time
    ]
    if not eligible:
        return None
    eligible.sort(key=lambda b: b.timestamp)
    return eligible[-1]


def _rolling_z(values: list[float], window: int) -> float:
    sample = values[-window:]
    if len(sample) < 2:
        return 0.0
    sd = pstdev(sample)
    return (sample[-1] - mean(sample)) / sd if sd > 0 else 0.0


def engineer_features(
    bars: Iterable[MarketBar],
    *,
    z_window: int = 20,
    schema_version: str = "features-v1",
) -> list[FeatureRow]:
    """Create causal per-bar features; each row uses data available by its bar receipt."""
    data = list(bars)
    if z_window < 2:
        raise ValueError("z_window must be >= 2")
    if not data:
        return []
    key = {(b.instrument, b.venue, b.timeframe) for b in data}
    if len(key) != 1:
        raise ValueError("feature engineering accepts one instrument/venue/timeframe series")
    if any(not b.is_closed for b in data):
        raise ValueError("features accept closed bars only")
    if any(data[i].timestamp >= data[i + 1].timestamp for i in range(len(data) - 1)):
        raise ValueError("bars must be strictly chronological")
    closes = [b.close for b in data]
    returns = [0.0]
    for i in range(1, len(closes)):
        if closes[i - 1] <= 0 or closes[i] <= 0:
            raise ValueError("log returns require positive closes")
        returns.append(log(closes[i] / closes[i - 1]))
    rows = []
    for i, bar in enumerate(data):
        window = data[max(0, i - z_window + 1):i + 1]
        ranges = [max(x.high - x.low,
                      abs(x.high - data[max(0, i - z_window + j - 1)].close) if j else x.high-x.low,
                      abs(x.low - data[max(0, i - z_window + j - 1)].close) if j else x.high-x.low)
                  for j, x in enumerate(window)]
        atr = mean(ranges) if ranges else 0.0
        ret_window = returns[max(0, i - z_window + 1):i + 1]
        values = {
            "log_return_1": returns[i],
            "rolling_return_z": _rolling_z(returns[:i + 1], z_window),
            "atr": atr,
            "atr_normalized_range": (bar.high - bar.low) / atr if atr > 0 else 0.0,
            "volume": bar.volume,
            "volume_z": _rolling_z([x.volume for x in data[:i + 1]], z_window),
            "close_location": ((bar.close - bar.low) / (bar.high - bar.low)
                               if bar.high > bar.low else 0.5),
            "realized_volatility": pstdev(ret_window) if len(ret_window) > 1 else 0.0,
        }
        if not all(isfinite(v) for v in values.values()):
            raise ValueError("feature calculation produced non-finite value")
        rows.append(FeatureRow(bar.instrument, bar.venue, bar.timeframe,
                               bar.timestamp, bar.received_at, schema_version, values))
    return rows


def fractional_difference(values: Iterable[float], order: float, *,
                          threshold: float = 1e-5, max_weights: int = 1000,
                          full_window: bool = False) -> list[float | None]:
    """Fixed-width fractional differencing; weights truncated by magnitude.

    With full_window=True, early partial-window observations are unavailable.
    The default retains the older partial-window feature for compatibility.
    No stationarity or predictive efficacy is implied.
    """
    data = list(values)
    if not 0 <= order <= 1 or not 0 < threshold < 1 or max_weights < 1 or not all(isfinite(v) for v in data):
        raise ValueError("invalid fractional-difference parameters")
    weights = [1.0]
    for k in range(1, max_weights):
        nxt = -weights[-1] * (order - k + 1) / k
        if abs(nxt) < threshold:
            break
        weights.append(nxt)
    out = []
    for i in range(len(data)):
        n = min(i + 1, len(weights))
        out.append(None if full_window and n < len(weights) else
                   sum(weights[j] * data[i - j] for j in range(n)))
    return out


def build_activity_bars(
    ticks: Iterable[MarketBar],
    threshold: float,
    *,
    mode: Literal["volume", "dollar", "tick_imbalance"] = "volume",
    output_timeframe: str = "ACTIVITY",
) -> list[MarketBar]:
    """Aggregate chronologically ordered input bars at activity thresholds.

    This is a bar aggregation primitive, not a substitute for exchange tick data.
    tick_imbalance uses signed close-open volume and is only a proxy when true
    aggressor-side trade data is unavailable.
    """
    data = list(ticks)
    if not isfinite(threshold) or threshold <= 0:
        raise ValueError("threshold must be positive and finite")
    if mode not in {"volume", "dollar", "tick_imbalance"}:
        raise ValueError("unsupported activity-bar mode")
    if any(not b.is_closed for b in data):
        raise ValueError("activity bars require closed input bars")
    if any(data[i].timestamp >= data[i + 1].timestamp for i in range(len(data) - 1)):
        raise ValueError("input bars must be strictly chronological")
    if len({(b.instrument, b.venue) for b in data}) > 1:
        raise ValueError("activity bars accept one instrument/venue at a time")
    result = []
    bucket: list[MarketBar] = []
    total = 0.0
    for bar in data:
        bucket.append(bar)
        if mode == "volume":
            total += bar.volume
        elif mode == "dollar":
            total += bar.volume * bar.close
        else:
            total += (1 if bar.close > bar.open else -1 if bar.close < bar.open else 0) * bar.volume
        reached = total >= threshold if mode != "tick_imbalance" else abs(total) >= threshold
        if reached:
            result.append(MarketBar(
                instrument=bar.instrument, venue=bar.venue, timeframe=output_timeframe,
                timestamp=bucket[0].timestamp, received_at=max(x.received_at for x in bucket),
                open=bucket[0].open, high=max(x.high for x in bucket),
                low=min(x.low for x in bucket), close=bar.close,
                volume=sum(x.volume for x in bucket), volume_type=bar.volume_type,
                is_closed=True, source_id=f"{mode}:{bucket[0].timestamp.isoformat()}",
            ))
            bucket, total = [], 0.0
    return result


def forex_session_flags(timestamp: datetime, *, rollover_hour_utc: int | None = None,
                        rollover_minutes: int = 30) -> dict[str, bool]:
    """Indicative DST-aware FX sessions; default rollover is 17:00 New York.
    Explicit rollover_hour_utc overrides the local clock when broker-specific.
    """
    if timestamp.tzinfo is None or timestamp.utcoffset() != timedelta(0):
        raise ValueError("timestamp must be UTC-aware")
    if (rollover_hour_utc is not None and not 0 <= rollover_hour_utc <= 23) or rollover_minutes < 0:
        raise ValueError("invalid rollover window")
    from .temporal import temporal_context
    from zoneinfo import ZoneInfo
    sessions=temporal_context(timestamp).sessions
    clock=timestamp.astimezone(ZoneInfo("America/New_York")) if rollover_hour_utc is None else timestamp
    minute = clock.hour * 60 + clock.minute
    center = (17 if rollover_hour_utc is None else rollover_hour_utc) * 60
    distance = min((minute - center) % 1440, (center - minute) % 1440)
    return {
        "london": "london" in sessions,
        "new_york": "new_york" in sessions,
        "london_new_york_overlap": "london" in sessions and "new_york" in sessions,
        "rollover_block": distance <= rollover_minutes,
    }


def aggregate_closed_utc(bars: Iterable[MarketBar], target_timeframe: str, *, as_of: datetime) -> list[MarketBar]:
    """Strict UTC continuous-market aggregation; never manufacture missing bars.

    Caller must establish that UTC buckets are the correct venue convention.
    FX/CFD session-based daily bars should be supplied from a verified native feed.
    """
    from hashlib import sha256
    if as_of.utcoffset() != timedelta(0):
        raise ValueError("UTC decision time required")
    data=list(bars)
    if not data: return []
    if any(not isinstance(b,MarketBar) for b in data):
        raise ValueError("invalid bar")
    if len({(b.instrument,b.venue,timeframe_seconds(b.timeframe),b.volume_type) for b in data})!=1:
        raise ValueError("mixed series or volume convention")
    seconds=timeframe_seconds(data[0].timeframe); target=timeframe_seconds(target_timeframe)
    if target < seconds or target % seconds or any(a.timestamp>=b.timestamp for a,b in zip(data,data[1:])):
        raise ValueError("invalid bucket width or chronology")
    buckets={}
    for b in data:
        if b.timestamp.microsecond or int(b.timestamp.timestamp())%seconds:
            raise ValueError("unaligned source bar")
        if not b.is_closed or completed_at(b)>as_of or b.received_at>as_of:
            continue
        if b.received_at<completed_at(b):
            raise ValueError("receipt predates source completion")
        start=datetime.fromtimestamp((int(b.timestamp.timestamp())//target)*target,timezone.utc)
        buckets.setdefault(start,[]).append(b)
    out=[]
    for start,group in sorted(buckets.items()):
        count=target//seconds
        if len(group)!=count or any(b.timestamp!=start+timedelta(seconds=i*seconds) for i,b in enumerate(group)):
            continue
        end=start+timedelta(seconds=target)
        receipt=max(b.received_at for b in group)
        if end>as_of or receipt>as_of:continue
        digest=sha256('|'.join(f'{b.timestamp.isoformat()}:{b.source_id or "unknown"}' for b in group).encode()).hexdigest()
        out.append(MarketBar(group[0].instrument,group[0].venue,target_timeframe,start,max(end,receipt),
            group[0].open,max(b.high for b in group),min(b.low for b in group),group[-1].close,
            sum(b.volume for b in group),group[0].volume_type,source_id='utc-aggregate:'+digest))
    return out
