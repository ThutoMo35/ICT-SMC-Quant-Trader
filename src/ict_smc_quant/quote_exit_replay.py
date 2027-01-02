"""Research-only historical top-of-book episode simulation; never orders.

The caller supplies recorded quote events in source order. Event timestamps are
exchange times, not proof of the historical client receipt time or actual fill.
"""
from bisect import bisect_left
from math import isfinite
from fractions import Fraction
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
    direction = int(direction)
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
    # Compare endpoint times as exact Python integers: numpy mixed
    # signed/unsigned scalar searches/subtractions can round or overflow.
    # The first entry must be strictly before the horizon, not the quote
    # that would also be used as the timed exit.
    i = bisect_left(t, start_ms, key=int)
    j = bisect_left(t, end_ms, key=int)
    if (i >= j or j >= len(t) or int(t[i])-start_ms > max_gap_ms
            or int(t[j])-end_ms > max_gap_ms):
        return unavailable("missing_entry_or_exit")
    # The entire path is already monotonic. Unsigned 64-bit modular
    # subtraction represents every nonnegative gap between integral
    # timestamps of up to 64 bits, including across signed zero.
    # Keep the scan vectorized for high-volume quote archives.
    if (max_gap_ms < 2**64-1
            and np.any(np.diff(t[i:j+1].astype(np.uint64, copy=False)) > np.uint64(max_gap_ms))):
        return unavailable("uncovered_quote_gap")
    entry = float(a[i] if direction == 1 else b[i])
    spread = float(a[i]-b[i])
    risk = 1.5*float(atr)
    stop, target = entry-direction*risk, entry+direction*2*risk
    if (not all(isfinite(x) and x > 0 for x in (risk, stop, target))
            or not (stop < entry < target if direction == 1 else target < entry < stop)):
        return unavailable("invalid_protection")
    # A replay cannot score an entry when its first executable quote has
    # already crossed either planned protection boundary.  Without this
    # guard, the entry quote itself is counted as a stop/target fill and
    # creates a fictitious historical outcome.
    entry_mark = float((b if direction == 1 else a)[i])
    entry_stop_crossed = entry_mark <= stop if direction == 1 else entry_mark >= stop
    entry_target_crossed = entry_mark >= target if direction == 1 else entry_mark <= target
    if entry_stop_crossed or entry_target_crossed:
        return unavailable("entry_protection_crossed")
    # Include entry-event liquidation quote so an excessive spread cannot hide
    # a stop already crossed. Protective stop fills at observed executable side.
    q = (b if direction == 1 else a)[i:j+1]
    gains = direction*(q-entry)
    def first(mask):
        hits = np.flatnonzero(mask)
        return int(hits[0]) if len(hits) else len(q)
    # Only a handful of final outcomes need exact arithmetic. Preserve
    # finite binary64 quote/ATR inputs without multiplying extreme fees
    # into overflow or rounding tiny fee distances to zero before dividing
    # by risk. The high-volume quote path remains vectorized.
    e, r = Fraction(entry), Fraction(risk)
    fees = tuple(Fraction(float(c)) for c in costs_bps)
    spread_bps = float(Fraction(spread)/e*10000)
    try:
        cost_distance = float(e*max(fees)/10000)
    except OverflowError:
        # A fee beyond the largest finite price distance cannot be covered
        # by an observed gain. It must never arm the break-even rule.
        cost_distance = None

    def outcome(k, status, price=None):
        p = float(q[k] if price is None else price)
        gross = direction*(Fraction(p)-e)
        return ExitOutcome(status, entry, p, int(t[i+k]), spread_bps,
            tuple(float(gross/e*10000-c) for c in fees),
            tuple(float((gross-e*c/10000)/r) for c in fees))
    def fixed(be=False):
        # Compare the executable price to the same representable levels
        # used at entry and in target fills. A rounded price touch need
        # not equal the nominal ATR distance after subtraction.
        stop_at = first(q <= stop if direction == 1 else q >= stop)
        target_at = first(q >= target if direction == 1 else q <= target)
        ratcheted = False
        if be and cost_distance is not None:
            # Cost-aware break-even covers the most adverse declared fee.
            arm_at = first((gains >= risk) & (gains > cost_distance))
            if arm_at < min(stop_at, target_at, len(q)):
                # Ratchet after observing arm event; not retroactive on that event.
                touched = first((gains <= cost_distance) & (np.arange(len(q)) > arm_at))
                if touched < stop_at:
                    stop_at = touched
                    ratcheted = True
        if stop_at < len(q) and stop_at <= target_at:
            return outcome(stop_at, "break_even_stop" if ratcheted else "stop")
        if target_at < len(q):
            return outcome(target_at, "target", target)
        return outcome(len(q)-1, "time_exit")
    try:
        f = fixed()
        result = {"timed_reference": outcome(len(q)-1, "time_exit"), "fixed_protection": f,
                  "break_even": fixed(True), "spread_gated_fixed": f}
    except OverflowError:
        # Do not publish a partially scored paired experiment: a finite
        # reference result is required even if protection exited earlier.
        return unavailable("unrepresentable_metrics")
    if spread > .1*risk:
        result["spread_gated_fixed"] = ExitOutcome("spread_abstention", entry_spread_bps=spread_bps)
    return result


def replay_poi_limit(sequence, anchor, observations, *, spread_multiplier=1, cost_multiplier=1):
    """Replay one canonical POI protection receipt on bounded quote evidence.

    Frozen development protocol: one lower-timeframe bar for a pending
    limit; four bars from the decision for the final horizon. Strictly
    penetrating quotes only, not liquidity or queue evidence. No fill
    before the decision. Five-second event/receipt coverage, contiguous
    source-file sequence, explicit abstention on ambiguous same-ms events.
    Stop has priority at the observed liquidation side; target receives
    no favorable improvement. No size, broker or real order authority.

    The optional 2x stresses hold the original plan fixed. Spread stress
    widens observed bid/ask symmetrically around their midpoint; it does
    not fabricate a new raw source receipt. Costs are additional fee and
    slippage assumptions in bps, not spread charged twice.
    """
    from datetime import timedelta
    from .poi_sequence import _protection_review, _stamp, POI_PAIRS
    from .spread_forecast import TimedSpreadQuote
    from .data_pipeline import timeframe_seconds
    from .order_simulation import Quote, spread_exceeds, liquidation_price, protection_crossings, simulate_limit

    result=dict(rule_version="poi-limit-quote-replay-v1",status="invalid_plan",
                actual_fill_observed=False,execution_authorized=False,
                bounded_quote_coverage=False,net_r=None,net_bps=None,
                entry=None,exit=None,entry_event_at=None,entry_received_at=None,
                exit_event_at=None,exit_received_at=None,
                observations=0,quote_file_sha256s=[])
    def done(status,covered=False):
        return dict(result,status=status,bounded_quote_coverage=covered)
    def stressed(q):
        mid=q.bid/2+q.ask/2
        half=(q.ask-q.bid)/2*spread_multiplier
        return Quote(q.timestamp,q.bid if spread_multiplier==1 else mid-half,
                     q.ask if spread_multiplier==1 else mid+half)
    try:
        if (type(spread_multiplier) is not int or spread_multiplier not in (1,2)
                or type(cost_multiplier) is not int or cost_multiplier not in (1,2)):
            return done("invalid_stress")
        result.update(spread_multiplier=spread_multiplier,cost_multiplier=cost_multiplier)
        p=sequence["protection_review"]
        if (sequence["status"]!="shadow_sequence" or sequence["entry_filled"] is not False
                or sequence["execution_authorized"] is not False
                or (sequence["higher_tf"],sequence["lower_tf"]) not in POI_PAIRS
                or sequence["direction"] not in ("bullish","bearish")
                or type(anchor) is not TimedSpreadQuote or p["status"]!="shadow_protection"
                or p!=_protection_review(sequence,anchor,p["max_spread"],p["extra_cost_bps"])):
            return done("invalid_plan")
        step=timedelta(seconds=timeframe_seconds(sequence["lower_tf"]))
        start=_stamp(p["as_of"]);expires=start+step;horizon=start+4*step
        cap=p["max_spread"];limit=p["entry_midpoint"];stop=p["stop"];target=p["target"]
        invalidation=p["sweep_extreme"];risk=p["risk_distance"]
        cost=p["extra_round_trip_cost"]*cost_multiplier
        if not isfinite(cost) or not isfinite(risk+cost):return done("invalid_stress")
        side="buy" if p["direction"]=="bullish" else "sell";d=1 if side=="buy" else -1
        prev=anchor.quote;prev_receipt=anchor.received_at
        seen={prev.source_file_sha256}
        result.update(sequence_id=p["sequence_id"],instrument=p["instrument"],venue=p["venue"],
                      direction=p["direction"],receipt_basis=anchor.receipt_basis,
                      source_id=prev.source_id,decision_at=start.isoformat(),
                      limit_expires_at=expires.isoformat(),position_horizon_at=horizon.isoformat(),
                      hypothetical_limit=limit,planned_stop=stop,planned_target=target,
                      extra_round_trip_cost=cost,quote_file_sha256s=[prev.source_file_sha256])
        aq=stressed(prev)
        if spread_exceeds(aq,cap) or not (aq.bid>limit if side=="buy" else aq.ask<limit):
            return done("stress_anchor_unqualified")
        # Anchor is observed at/before the decision. Nothing after that
        # enters the replay until a fresh strictly later event AND receipt.
        for item in observations:
            if type(item) is not TimedSpreadQuote:return done("invalid_quote_path")
            q=item.quote
            if ((q.instrument,item.venue,q.source_id,item.receipt_basis)!=
                    (p["instrument"],p["venue"],anchor.quote.source_id,anchor.receipt_basis)):
                return done("quote_scope_mismatch")
            if (q.timestamp<=max(start,prev.timestamp) or item.received_at<=max(start,prev_receipt)):
                return done("nonmonotonic_quote_path")
            if (q.timestamp-prev.timestamp>timedelta(seconds=5)
                    or item.received_at-prev_receipt>timedelta(seconds=5)
                    or item.received_at-q.timestamp>timedelta(seconds=5)):
                return done("uncovered_quote_gap")
            file=q.source_file_sha256
            if file==prev.source_file_sha256:
                if q.sequence!=prev.sequence+1:return done("source_sequence_gap")
            else:
                if file in seen or q.sequence!=0:return done("source_sequence_gap")
                seen.add(file);result["quote_file_sha256s"].append(file)
            prev=q;prev_receipt=item.received_at
            result["observations"]+=1
            observed=stressed(q)
            # Pending order expiry is strict in both event and observation
            # time, so a late quote cannot supply a fictitious timely fill.
            when=max(q.timestamp,item.received_at)
            mark=liquidation_price(side,observed.bid,observed.ask)
            if result["entry"] is None:
                if when>=expires:return done("expired",True)
                if d*(mark-invalidation)<=0:return done("pre_entry_invalidated",True)
                if spread_exceeds(observed,cap):return done("spread_veto",True)
                # Reuse the canonical limit test for the executable-side
                # threshold and invalidation, then require strict penetration.
                status,_=simulate_limit([observed],side=side,limit=limit,submitted_at=start,
                    expires_at=expires,stop=stop,target=target,max_spread=cap)
                executable=observed.ask if side=="buy" else observed.bid
                if status=="hypothetical_touch" and d*(executable-limit)<0:
                    result.update(entry=limit,entry_event_at=q.timestamp.isoformat(),
                                  entry_received_at=item.received_at.isoformat())
                continue
            hit_stop,hit_target=protection_crossings(side,observed.bid,observed.ask,stop=stop,target=target)
            if hit_stop:status,price="stop",mark
            elif hit_target and d*(mark-target)>0:status,price="target",target
            elif when>=horizon:status,price="time_exit",mark
            else:continue
            gross=d*(price-limit)
            net=gross-cost;net_r=net/(risk+cost);net_bps=net/limit*10000
            if not all(isfinite(v) for v in (gross,net,net_r,net_bps)):return done("invalid_outcome")
            result.update(exit=price,exit_event_at=q.timestamp.isoformat(),exit_received_at=item.received_at.isoformat(),
                          net_r=net_r,net_bps=net_bps,gross_price_change=gross)
            return done(status,True)
        return done("unresolved_position" if result["entry"] is not None else "unresolved_pending")
    except (TypeError,ValueError,AttributeError,KeyError,OverflowError,ZeroDivisionError):
        return done("invalid_plan" if result["observations"]==0 else "invalid_quote_path")
