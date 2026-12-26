"""Single-process, shared simulation account. No broker operations."""
from contextlib import contextmanager
from dataclasses import replace
from datetime import timedelta
from math import isfinite
from threading import RLock

from .risk_boundary import evaluate


def _allocate(s, p, sign):
    units = p.quantity * p.multiplier * p.fx_to_account
    loss = abs(p.entry - p.stop) * units + p.cost_and_gap_reserve
    return replace(s, reserved_loss=max(0, s.reserved_loss + sign * loss),
                   gross_notional=max(0, s.gross_notional + sign * p.entry * units),
                   free_margin=s.free_margin - sign * p.required_margin)


class ReservationBook:
    def __init__(self, snapshot, limits):
        self._snapshot = snapshot
        self._limits = limits
        self._lock = RLock()
        self._orders = {}
        self._clock = snapshot.observed_at

    def _advance(self, now):
        if now.utcoffset() != timedelta(0) or now < self._clock:
            raise ValueError("account events must be chronological UTC")
        self._clock = now

    @contextmanager
    def quote_batch(self, now):
        """Serialize each quote's exits and entries against account operations."""
        with self._lock:
            self._advance(now)
            try:
                yield
            except Exception:
                self.halt()
                raise

    def halt(self):
        """Latch an account-wide halt. Protective exits remain available."""
        with self._lock:
            self._snapshot = replace(self._snapshot, kill_switch=True)

    def reserve(self, order_id, proposal, now):
        with self._lock:
            if not isinstance(order_id, str) or not order_id.strip():
                return ("invalid_id",)
            if order_id in self._orders:
                return ("duplicate_order",)
            if now.utcoffset() != timedelta(0) or now < self._clock:
                return ("invalid_clock",)
            reasons = evaluate(proposal, self._snapshot, self._limits, now, mode="simulation")
            if reasons:
                return reasons
            self._advance(now)
            self._snapshot = _allocate(self._snapshot, proposal, 1)
            self._orders[order_id] = (proposal, "pending")
            return ()

    def _require(self, order_id, expected):
        proposal, state = self._orders[order_id]
        if state != expected:
            raise ValueError("invalid transition")
        return proposal

    def transition(self, order_id, state):
        with self._lock:
            p = self._require(order_id, "pending")
            if state not in ("cancelled", "expired"):
                raise ValueError("use fill with a timestamp and execution price")
            self._snapshot = _allocate(self._snapshot, p, -1)
            self._orders[order_id] = (p, state)

    def fill(self, order_id, now, price):
        """Reprice and reauthorize atomically, excluding only this reservation."""
        with self._lock:
            p = self._require(order_id, "pending")
            self._advance(now)
            base = _allocate(self._snapshot, p, -1)
            actual = replace(p, entry=price)
            reasons = evaluate(actual, base, self._limits, now, mode="simulation")
            if reasons:
                self._snapshot = base
                self._orders[order_id] = (p, "cancelled")
                return reasons
            self._snapshot = _allocate(base, actual, 1)
            self._orders[order_id] = (actual, "filled")
            return ()

    def settle(self, order_id, now, price, cost=0.0):
        """Realize the full exit once. The risk buffer is not a fee."""
        with self._lock:
            p = self._require(order_id, "filled")
            if not (isfinite(price) and price > 0 and isfinite(cost) and cost >= 0):
                raise ValueError("invalid settlement")
            direction = 1 if p.side == "buy" else -1
            net = direction * (price - p.entry) * (p.quantity * p.multiplier * p.fx_to_account) - cost
            base = _allocate(self._snapshot, p, -1)
            equity = base.equity + net
            margin = base.free_margin + net
            if not all(map(isfinite, (net, equity, margin))):
                self.halt()
                raise ValueError("settlement overflow")
            self._advance(now)
            self._snapshot = replace(base, equity=equity, free_margin=margin,
                                     peak_equity=max(base.peak_equity, equity),
                                     healthy=base.healthy and equity > 0 and margin >= 0)
            self._orders[order_id] = (p, "closed")
            return net

    @property
    def snapshot(self):
        with self._lock:
            return self._snapshot
