"""Deterministic Candle Range Theory and Opening Range Breakout scanners."""
from __future__ import annotations
from dataclasses import dataclass
from datetime import time, timedelta
from hashlib import sha256
from typing import Iterable
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from .contracts import MarketBar, SetupCandidate, SetupState
from .data_pipeline import timeframe_seconds


@dataclass(frozen=True, slots=True)
class CRTConfig:
    reference_bars: int = 1
    max_age_bars: int = 12
    minimum_range: float = 0.0
    rule_version: str = "crt-range-v1"

    def __post_init__(self) -> None:
        if self.reference_bars < 1 or self.max_age_bars < 1:
            raise ValueError("CRT reference_bars and max_age_bars must be positive")
        if self.minimum_range < 0:
            raise ValueError("minimum_range cannot be negative")


@dataclass(frozen=True, slots=True)
class ORBConfig:
    timezone: str = "America/New_York"
    session_start: str = "09:30"
    opening_range_bars: int = 15
    max_session_minutes: int = 390
    breakout_buffer: float = 0.0
    require_retest: bool = False
    rule_version: str = "orb-session-v1"

    def __post_init__(self) -> None:
        try:
            ZoneInfo(self.timezone)
        except ZoneInfoNotFoundError as exc:
            raise ValueError(f"unknown timezone: {self.timezone}") from exc
        try:
            hour, minute = (int(part) for part in self.session_start.split(":"))
            time(hour, minute)
        except (ValueError, TypeError) as exc:
            raise ValueError("session_start must use HH:MM") from exc
        if self.opening_range_bars < 1 or self.max_session_minutes < 1:
            raise ValueError("ORB range bars and session duration must be positive")
        if self.breakout_buffer < 0:
            raise ValueError("breakout_buffer cannot be negative")


def _validate(bars: list[MarketBar]) -> None:
    if any(not b.is_closed for b in bars):
        raise ValueError("strategy scanners accept closed bars only")
    if any(b.timestamp >= bars[i + 1].timestamp for i, b in enumerate(bars[:-1])):
        raise ValueError("bars must be strictly chronological")
    if len({(b.instrument, b.venue, b.timeframe) for b in bars}) > 1:
        raise ValueError("scan accepts one instrument/venue/timeframe series at a time")


def _candidate(bar: MarketBar, kind: str, direction: str, score: int,
               evidence: dict, reference: float, invalidation: float,
               rule_version: str, zone: tuple[float, float] | None = None) -> SetupCandidate:
    identity = "|".join((bar.instrument, bar.venue, bar.timeframe,
                         bar.timestamp.isoformat(), kind, direction, rule_version,
                         str(evidence.get("reference_time", ""))))
    return SetupCandidate(
        setup_id=sha256(identity.encode()).hexdigest()[:24],
        instrument=bar.instrument, venue=bar.venue, timeframe=bar.timeframe,
        setup_type=kind, direction=direction, detected_at=bar.timestamp,
        evidence_score=min(100, score),
        evidence={**evidence, "score_is_probability": False},
        reference_level=reference, invalidation_level=invalidation,
        entry_zone_low=zone[0] if zone else None,
        entry_zone_high=zone[1] if zone else None,
        state=SetupState.WATCHLIST, rule_version=rule_version,
    )


def scan_crt(bars: Iterable[MarketBar], config: CRTConfig | None = None) -> list[SetupCandidate]:
    """Detect a reference range raid/reclaim within its configured validity window.

    The reference range is built from the preceding N closed bars. Each later
    bar up to max_age_bars can raid one side and reclaim it. The opposite
    boundary is a theoretical draw, not a promised target.
    """
    cfg = config or CRTConfig()
    data = list(bars)
    _validate(data)
    found: list[SetupCandidate] = []
    for ref_end in range(cfg.reference_bars - 1, len(data) - 1):
        reference = data[ref_end - cfg.reference_bars + 1:ref_end + 1]
        if any(y.timestamp-x.timestamp!=timedelta(seconds=timeframe_seconds(x.timeframe)) for x,y in zip(reference,reference[1:])):continue
        ref_high = max(item.high for item in reference)
        ref_low = min(item.low for item in reference)
        if ref_high - ref_low < cfg.minimum_range:
            continue
        ref_time = reference[0].timestamp.isoformat()
        last_index = min(len(data), ref_end + cfg.max_age_bars + 1)
        for i in range(ref_end + 1, last_index):
            bar = data[i]
            if bar.timestamp-data[i-1].timestamp!=timedelta(seconds=timeframe_seconds(bar.timeframe)):break
            shared_evidence = {
                "reference_time": ref_time,
                "reference_bars": cfg.reference_bars,
                "reference_high": ref_high,
                "reference_low": ref_low,
                "age_bars": i - ref_end,
            }
            if bar.high > ref_high and bar.close < ref_high:
                found.append(_candidate(
                    bar, "crt_bearish_range_reversal", "bearish", 65,
                    {**shared_evidence, "crt": "high_raid_reclaim",
                     "opposite_range_draw": ref_low, "sweep_extreme": bar.high},
                    ref_high, bar.high, cfg.rule_version, (ref_low, ref_high)))
            if bar.low < ref_low and bar.close > ref_low:
                found.append(_candidate(
                    bar, "crt_bullish_range_reversal", "bullish", 65,
                    {**shared_evidence, "crt": "low_raid_reclaim",
                     "opposite_range_draw": ref_high, "sweep_extreme": bar.low},
                    ref_low, bar.low, cfg.rule_version, (ref_low, ref_high)))
    unique = {item.setup_id: item for item in found}
    return sorted(unique.values(), key=lambda item: (item.detected_at, item.setup_id))

def scan_orb(bars: Iterable[MarketBar], config: ORBConfig | None = None) -> list[SetupCandidate]:
    """Detect close-confirmed breaks of the first N bars after local session start.

    IANA timezone conversion handles DST. Market holidays and early closes are
    not inferred; users must configure the correct exchange session calendar.
    """
    cfg = config or ORBConfig()
    data = list(bars)
    _validate(data)
    zone = ZoneInfo(cfg.timezone)
    hour, minute = (int(part) for part in cfg.session_start.split(":"))
    sessions: dict[str, list[MarketBar]] = {}
    for bar in data:
        local = bar.timestamp.astimezone(zone)
        if local.time().replace(tzinfo=None) < time(hour, minute):
            continue
        sessions.setdefault(local.date().isoformat(), []).append(bar)

    found: list[SetupCandidate] = []
    for session_date, session_bars in sessions.items():
        if len(session_bars) <= cfg.opening_range_bars:
            continue
        opening = session_bars[:cfg.opening_range_bars]
        step=timedelta(seconds=timeframe_seconds(opening[0].timeframe))
        start=opening[0].timestamp.astimezone(zone)
        if (start.hour,start.minute,start.second)!=(hour,minute,0) or any(y.timestamp-x.timestamp!=step for x,y in zip(opening,opening[1:])):
            continue
        range_high = max(item.high for item in opening)
        range_low = min(item.low for item in opening)
        range_end = opening[-1].timestamp
        previous=opening[-1]
        for bar in session_bars[cfg.opening_range_bars:]:
            if bar.timestamp-previous.timestamp!=step:break
            previous=bar
            local = bar.timestamp.astimezone(zone)
            elapsed = (local.hour * 60 + local.minute) - (hour * 60 + minute)
            if elapsed > cfg.max_session_minutes:
                break
            if bar.close > range_high + cfg.breakout_buffer:
                if cfg.require_retest and bar.low > range_high + cfg.breakout_buffer:
                    continue
                found.append(_candidate(
                    bar, "orb_bullish_breakout", "bullish", 60,
                    {"orb": "close_above_opening_range", "session_date": session_date,
                     "timezone": cfg.timezone, "opening_range_end": range_end.isoformat(),
                     "opening_range_high": range_high, "opening_range_low": range_low,
                     "retest_required": cfg.require_retest},
                    range_high, range_low, cfg.rule_version,
                    (range_high, range_high + cfg.breakout_buffer)))
                break
            if bar.close < range_low - cfg.breakout_buffer:
                if cfg.require_retest and bar.high < range_low - cfg.breakout_buffer:
                    continue
                found.append(_candidate(
                    bar, "orb_bearish_breakout", "bearish", 60,
                    {"orb": "close_below_opening_range", "session_date": session_date,
                     "timezone": cfg.timezone, "opening_range_end": range_end.isoformat(),
                     "opening_range_high": range_high, "opening_range_low": range_low,
                     "retest_required": cfg.require_retest},
                    range_low, range_high, cfg.rule_version,
                    (range_low - cfg.breakout_buffer, range_low)))
                break
    unique = {item.setup_id: item for item in found}
    return sorted(unique.values(), key=lambda item: item.detected_at)


def h4_m15_context(reference: MarketBar, bars: Iterable[MarketBar], *, as_of) -> dict:
    """Shadow-only CRT raid / AMD expansion proxy / MSS-FVG sequence.

    One completed H4 reference, valid for the following four hours.
    No orders, scores, or changes to the protected scanner.
    """
    from datetime import timedelta
    from .scanner import scan_bars, ScannerConfig

    step = timedelta(minutes=15)
    start = reference.timestamp + 16 * step
    end = start + 16 * step
    data = list(bars)
    _validate(data)
    result = {"rule_version": "h4-m15-shadow-v1", "qualified": False,
              "execution_authorized": False, "stage": "waiting"}
    if (reference.timeframe.lower() not in ("h4", "4h") or not reference.is_closed
            or not start <= reference.received_at <= as_of < end
            or reference.open == reference.close):
        return {**result, "stage": "invalid_reference"}
    if any(b.timeframe.lower() not in ("m15", "15m")
           or (b.instrument, b.venue) != (reference.instrument, reference.venue)
           or not b.timestamp + step <= b.received_at <= as_of for b in data):
        return {**result, "stage": "invalid_series"}
    window = [b for b in data if b.timestamp >= start]
    if not window or any(b.timestamp != start + i * step for i, b in enumerate(window)):
        return {**result, "stage": "missing_bars"}
    bullish = reference.close > reference.open
    direction = "bullish" if bullish else "bearish"
    boundary = reference.low if bullish else reference.high
    target = reference.high if bullish else reference.low
    wick = (boundary, reference.open) if bullish else (reference.open, boundary)
    result.update(direction=direction, reference_time=reference.timestamp.isoformat(),
                  wick_zone=wick, target=target)
    # Reuse the baseline detector without its evidence threshold for structural
    # observations only; never feed these candidates into execution.
    events = scan_bars(data, ScannerConfig(lookback=3, atr_period=3,
                                          minimum_evidence_score=0))
    by_time = {}
    for event in events:
        by_time.setdefault(event.detected_at, []).append(event)
    sweep = None
    broken = False
    zone = None
    for b in window:
        if (b.high >= target if bullish else b.low <= target):
            return {**result, "stage": "target_already_touched"}
        if sweep is None:
            raid = b.low < boundary < b.close if bullish else b.high > boundary > b.close
            if raid:
                sweep = b.low if bullish else b.high
                result.update(stage="crt_reclaim", sweep_time=b.timestamp.isoformat())
            continue
        if (b.low <= sweep if bullish else b.high >= sweep):
            return {**result, "stage": "invalidated"}
        matching = [e for e in by_time.get(b.timestamp, []) if e.direction == direction]
        kinds = {e.setup_type for e in matching}
        if "bos_continuation" in kinds and "cisd_displacement_proxy" in kinds:
            broken = True
            result["stage"] = "amd_expansion_mss_proxy"
        if zone is not None:
            lo, hi = zone
            if (b.close < lo if bullish else b.close > hi):
                return {**result, "stage": "fvg_invalidated"}
            if b.low <= hi and b.high >= lo:
                return {**result, "stage": "fvg_retest", "qualified": b is window[-1],
                        "entry_zone": zone, "invalidation": sweep,
                        "retest_time": b.timestamp.isoformat()}
        elif broken:
            for e in matching:
                if e.setup_type == "fvg_continuation":
                    lo, hi = max(wick[0], e.entry_zone_low), min(wick[1], e.entry_zone_high)
                    if lo < hi:
                        zone = (lo, hi)
                        result.update(stage="fvg_waiting_retest", entry_zone=zone)
                        break
    return result


def session_opening_context(bars, *, as_of):
    """Point-in-time first two M15 opening bars and causal post-range states.

    The level is retained independently of breakout. Market clock is indicative;
    no broker holiday, availability, fill, or future direction claim.
    """
    from datetime import datetime, timezone
    from .temporal import SESSION_OPENINGS, temporal_context
    from .data_pipeline import completed_at
    data=list(bars)
    if as_of.utcoffset()!=timedelta(0):
        raise ValueError("UTC decision required")
    if any(timeframe_seconds(b.timeframe)!=900 for b in data):
        raise ValueError("M15 required")
    # Exclude all partial or not-yet-received candles before scanning.
    eligible=[b for b in data if b.is_closed and completed_at(b)<=as_of and b.received_at<=as_of]
    _validate(eligible)
    if any(b.received_at<completed_at(b) or b.low<=0 for b in eligible):
        raise ValueError("invalid opening history")
    lookup={b.timestamp:b for b in eligible}; step=timedelta(minutes=15)
    ctx=temporal_context(as_of)
    results=[]
    for name,tz,clock in SESSION_OPENINGS:
        zone=ZoneInfo(tz); local=as_of.astimezone(zone)
        hour,minute=map(int,clock.split(":"))
        start=datetime.combine(local.date(),time(hour,minute),tzinfo=zone).astimezone(timezone.utc)
        end=start+2*step
        row=dict(session=name,open_utc=start.isoformat(),range_end_utc=end.isoformat(),
                 state="waiting",bias="neutral",high=None,low=None,execution_authorized=False)
        if local.weekday()>=5 or ctx.fx_weekend:
            results.append(dict(row,state="non_session_day"));continue
        if as_of<end:
            results.append(dict(row,state="waiting_for_open" if as_of<start else "forming"));continue
        opening=[lookup.get(start+i*step) for i in range(2)]
        if any(b is None for b in opening):
            results.append(dict(row,state="missing_opening_bars"));continue
        hi=max(b.high for b in opening);lo=min(b.low for b in opening)
        range_at=max(b.received_at for b in opening)
        row.update(high=hi,low=lo,mid=(hi+lo)/2,state="range_complete",
                   available_at=range_at.isoformat(),range_available_at=range_at.isoformat(),
                   opening_candles=[dict(open_utc=b.timestamp.isoformat(),high=b.high,low=b.low) for b in opening])
        if as_of>=start+timedelta(hours=3):
            results.append(dict(row,state="window_complete"));continue
        later=[b for b in eligible if end<=b.timestamp<start+timedelta(hours=3)]
        if later and (later[0].timestamp!=end or any(b.timestamp-a.timestamp!=step for a,b in zip(later,later[1:])) or completed_at(later[-1])+step<=as_of):
            results.append(dict(row,state="discontinuous"));continue
        if not later:
            results.append(dict(row,state="range_complete" if as_of<end+step else "missing_followthrough"));continue
        # The opening range was knowable earlier than a subsequent sweep or
        # acceptance. Delayed receipts may also make an earlier candle the
        # last dependency to become visible. Do not backdate the bias.
        observation_at=max(range_at,*(b.received_at for b in later))
        row["available_at"]=observation_at.isoformat()
        last=later[-1]; compare=later[-2:]
        up=last.high>hi and lo<=last.close<=hi
        down=last.low<lo and lo<=last.close<=hi
        if up and down:row.update(state="double_sweep")
        elif up:row.update(state="high_sweep_rejection",bias="bearish")
        elif down:row.update(state="low_sweep_rejection",bias="bullish")
        elif len(compare)==2 and all(b.close>hi for b in compare):row.update(state="accepted_above",bias="bullish")
        elif len(compare)==2 and all(b.close<lo for b in compare):row.update(state="accepted_below",bias="bearish")
        elif last.close>hi:row.update(state="breakout_above_unconfirmed")
        elif last.close<lo:row.update(state="breakout_below_unconfirmed")
        else:row.update(state="inside_range")
        if row["bias"]!="neutral":row["bias_available_at"]=observation_at.isoformat()
        results.append(row)
    return results
