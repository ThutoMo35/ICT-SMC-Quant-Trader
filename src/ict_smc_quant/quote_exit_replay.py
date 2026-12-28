"""Research-only historical top-of-book episode simulation; never orders.

The caller supplies recorded quote events in source order. Event timestamps are
exchange times, not proof of the historical client receipt time or actual fill.
"""
from math import isfinite
from dataclasses import dataclass

VARIANTS = ("timed_reference", "fixed_protection", "break_even", "spread_gated_fixed")


@dataclass(frozen=True)
class ExitOutcome:
    status: str
    entry: float | None = None
    exit: float | None = None
    exit_time_ms: int | None = None
    entry_spread_bps: float | None = None
    net_bps: tuple[float, ...] = ()
    net_r: tuple[float, ...] = ()


def replay_episode(times, bids, asks, *, start_ms, end_ms, direction, atr,
                   costs_bps=(0, 6, 12), max_gap_ms=5000):
    """Run four fixed variants, preserving same-ms source ordering.

    Requires numpy (the existing ml extra). No fill-size, depth, client
    latency, actual commissions or order lifecycle claim. Reject the whole
    paired comparison on any invalid/uncovered quote window.
    """
    import numpy as np

    if (direction not in (-1, 1) or not isfinite(atr) or atr <= 0
            or type(start_ms) is not int or type(end_ms) is not int
            or end_ms <= start_ms or type(max_gap_ms) is not int or max_gap_ms <= 0
            or not costs_bps or any(not isfinite(c) or c < 0 for c in costs_bps)):
        raise ValueError("invalid episode")
    t = np.asarray(times)
    b, a = np.asarray(bids, dtype=float), np.asarray(asks, dtype=float)
    def unavailable(reason):
        return {v: ExitOutcome(reason) for v in VARIANTS}
    if (t.ndim != 1 or b.ndim != 1 or a.ndim != 1
            or len(t) != len(b) or len(t) != len(a)
            or not np.issubdtype(t.dtype, np.integer)):
        raise ValueError("invalid quote arrays")
    if not len(t):
        return unavailable("missing_quotes")
    if (np.any(t[1:] < t[:-1]) or not np.isfinite(b).all()
            or not np.isfinite(a).all() or np.any(b <= 0) or np.any(a < b)):
        return unavailable("invalid_quote_path")
    i = int(np.searchsorted(t, start_ms, side="left"))
    j = int(np.searchsorted(t, end_ms, side="left"))
    if i >= len(t) or j >= len(t) or t[i]-start_ms > max_gap_ms or t[j]-end_ms > max_gap_ms:
        return unavailable("missing_entry_or_exit")
    if np.any(np.diff(t[i:j+1]) > max_gap_ms):
        return unavailable("uncovered_quote_gap")
    entry = float(a[i] if direction == 1 else b[i])
    spread = float(a[i]-b[i])
    risk = 1.5*atr
    stop, target = entry-direction*risk, entry+direction*2*risk
    if min(stop, target) <= 0:
        return unavailable("invalid_protection")
    # Include entry-event liquidation quote so an excessive spread cannot hide
    # a stop already crossed. Protective stop fills at observed executable side.
    q = (b if direction == 1 else a)[i:j+1]
    gains = direction*(q-entry)
    def first(mask):
        hits = np.flatnonzero(mask)
        return int(hits[0]) if len(hits) else len(q)
    def outcome(k, status, price=None):
        p = float(q[k] if price is None else price)
        gross = direction*(p-entry)
        return ExitOutcome(status, entry, p, int(t[i+k]), spread/entry*10000,
            tuple(gross/entry*10000-c for c in costs_bps),
            tuple((gross-entry*c/10000)/risk for c in costs_bps))
    def fixed(be=False):
        stop_at = first(gains <= -risk)
        target_at = first(gains >= 2*risk)
        if be:
            # Cost-aware break-even covers the most adverse declared fee.
            cost_distance = entry*max(costs_bps)/10000
            arm_at = first((gains >= risk) & (gains > cost_distance))
            if arm_at < min(stop_at, target_at, len(q)):
                # Ratchet after observing arm event; not retroactive on that event.
                touched = first((gains <= cost_distance) & (np.arange(len(q)) > arm_at))
                if touched < stop_at:
                    stop_at = touched
        if stop_at < len(q) and stop_at <= target_at:
            return outcome(stop_at, "break_even_stop" if be and gains[stop_at] > -risk else "stop")
        if target_at < len(q):
            return outcome(target_at, "target", target)
        return outcome(len(q)-1, "time_exit")
    f = fixed()
    result = {"timed_reference": outcome(len(q)-1, "time_exit"), "fixed_protection": f,
              "break_even": fixed(True), "spread_gated_fixed": f}
    if spread > .1*risk:
        result["spread_gated_fixed"] = ExitOutcome("spread_abstention", entry_spread_bps=spread/entry*10000)
    return result
