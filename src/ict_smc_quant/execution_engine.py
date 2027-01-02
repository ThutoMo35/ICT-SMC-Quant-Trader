"""Risk-gated quote-driven execution prototype. No broker calls."""
from dataclasses import dataclass
from datetime import datetime, timedelta
from threading import RLock
from math import isfinite
from .reservations import ReservationBook
from .risk_boundary import Proposal
from .order_simulation import Quote, spread_exceeds, liquidation_price, protection_crossings
from .exit_research import activated_trailing_stop, ratchet

@dataclass(frozen=True)
class Intent:
    order_id: str
    proposal: Proposal
    instrument: str
    venue: str
    strategy_version: str
    evidence_id: str
    kind: str
    target: float
    submitted_at: datetime
    expires_at: datetime
    trailing_distance: float | None = None
    breakeven_after: float | None = None
    trailing_activation: float | None = None
    trailing_step: float | None = None
    max_holding_seconds: int | None = None

@dataclass(frozen=True)
class Event:
    order_id: str
    state: str
    at: datetime
    price: float | None = None

    net_pnl: float | None = None
    reasons: tuple[str, ...] = ()
    requested_entry: float | None = None
    side: str | None = None
    entry_risk_cash: float | None = None
    favorable_excursion_r: float | None = None
    adverse_excursion_r: float | None = None


def valid_max_holding_seconds(value):
    """Bounded whole-second simulation policy; None preserves the legacy path."""
    return value is None or (type(value) is int and 1<=value<=31*86400)


class ExecutionEngine:
    """Quote-driven, full-fill simulation with a shared account book."""

    def __init__(self, book: ReservationBook, instrument, venue, *,
                 max_spread=None, round_trip_cost=0.0):
        if not isinstance(book, ReservationBook):
            raise TypeError("account-level reservation book required")
        if not all(isinstance(v, str) and v.strip() for v in (instrument, venue)):
            raise ValueError("missing series identity")
        if max_spread is not None and not (isfinite(max_spread) and max_spread > 0):
            raise ValueError("invalid spread cap")
        if not isfinite(round_trip_cost) or round_trip_cost < 0:
            raise ValueError("invalid cost")
        self._book = book
        self._key = (instrument, venue)
        self._max_spread = max_spread
        self._cost = round_trip_cost
        self._lock = RLock()
        self._pending = {}
        self._positions = {}
        self._excursions = {}
        self._events = []
        self._last = None

    def submit(self, intent, now):
        with self._lock:
            p = intent.proposal
            if (intent.instrument, intent.venue) != self._key or not all(
                isinstance(v, str) and v.strip() for v in (intent.strategy_version, intent.evidence_id)
            ):
                return ("invalid_identity",)
            if (intent.kind not in ("market", "limit") or intent.submitted_at != now
                    or intent.expires_at.utcoffset() is None or now.utcoffset() is None
                    or intent.expires_at <= now or (self._last is not None and now < self._last)):
                return ("invalid_order",)
            if not isfinite(intent.target) or intent.target <= 0 or not (
                intent.target > p.entry if p.side == "buy" else intent.target < p.entry
            ):
                return ("invalid_target",)
            if any(x is not None and (not isfinite(x) or x <= 0)
                   for x in (intent.trailing_distance, intent.breakeven_after, intent.trailing_activation, intent.trailing_step)) or (
                    intent.trailing_distance is None and (intent.trailing_activation is not None or intent.trailing_step is not None)):
                return ("invalid_protection",)
            if not valid_max_holding_seconds(intent.max_holding_seconds):
                return ("invalid_holding_period",)
            if intent.max_holding_seconds is not None:
                try:
                    # Any legal fill occurs before expiry, so its deadline
                    # must be representable before reserving.
                    intent.expires_at + timedelta(seconds=intent.max_holding_seconds)
                except (OverflowError, ValueError):
                    return ("invalid_holding_period",)
            if self._cost > p.cost_and_gap_reserve:
                return ("insufficient_cost_reserve",)
            reasons = self._book.reserve(intent.order_id, p, now, series=self._key)
            if not reasons:
                self._pending[intent.order_id] = intent
                self._events.append(Event(intent.order_id, "pending", now, requested_entry=p.entry, side=p.side))
            return reasons

    def _cancel(self, oid, at, reason, state="cancelled"):
        self._book.transition(oid, state)
        del self._pending[oid]
        self._events.append(Event(oid, state, at, reasons=(reason,)))

    def cancel(self, oid, at, *, reason="operator"):
        with self._lock:
            if oid not in self._pending or at < self._pending[oid].submitted_at:
                raise ValueError("no pending order at that time")
            with self._book.quote_batch(at):
                self._cancel(oid, at, reason)
                return self._events[-1]

    def review_pending(self, at, *, block_reason=None):
        """Expire old intents and withdraw blocked entries. Open positions stay protected."""
        return tuple(e.order_id for e in self.review_pending_events(at, block_reason=block_reason))

    def review_pending_events(self, at, *, block_reason=None):
        """Return exactly the events from this review, without copying the full log."""
        with self._lock:
            ids = tuple(oid for oid, intent in self._pending.items()
                        if block_reason is not None or intent.expires_at <= at)
            if ids:
                with self._book.quote_batch(at):
                    for oid in ids:
                        if self._pending[oid].expires_at <= at:
                            self._cancel(oid, at, "expiry", "expired")
                        else:
                            self._cancel(oid, at, block_reason)
                return tuple(self._events[-len(ids):])
            return ()

    def _enter(self, i, q):
        oid, p = i.order_id, i.proposal
        if q.at <= i.submitted_at:
            return
        if q.at >= i.expires_at:
            return self._cancel(oid, q.at, "expiry", "expired")
        buy = p.side == "buy"
        price, mark = (q.ask, q.bid) if buy else (q.bid, q.ask)
        if not (p.stop < mark < i.target if buy else i.target < mark < p.stop):
            return self._cancel(oid, q.at, "invalidated")
        cap = self._max_spread
        if cap is None:
            cap = p.cost_and_gap_reserve / (p.quantity * p.multiplier * p.fx_to_account)
        wide = spread_exceeds(q, cap)
        missed = i.kind == "limit" and (price > p.entry if buy else price < p.entry)
        if wide or missed:
            if i.kind == "market":
                self._cancel(oid, q.at, "spread")
            return
        crossed_target = price >= i.target if buy else price <= i.target
        if crossed_target:
            return self._cancel(oid, q.at, "target_crossed")
        reasons = self._book.fill(oid, q.at, price)
        del self._pending[oid]
        if reasons:
            self._events.append(Event(oid, "cancelled", q.at, reasons=reasons))
            return
        self._book.mark(oid, q.at, mark, self._cost)
        deadline = (q.at+timedelta(seconds=i.max_holding_seconds)
                    if i.max_holding_seconds is not None else None)
        self._positions[oid] = (i, price, p.stop, deadline)
        units=p.quantity*p.multiplier*p.fx_to_account
        risk_cash=abs(price-p.stop)*units+p.cost_and_gap_reserve
        initial=(1 if buy else -1)*(mark-price)*units/risk_cash
        self._excursions[oid]=(max(0.,initial),max(0.,-initial),risk_cash)
        self._events.append(Event(oid, "hypothetical_fill", q.at, price, entry_risk_cash=risk_cash))

    def _protect(self, i, entry, stop, deadline, q):
        oid = i.order_id
        buy = i.proposal.side == "buy"
        mark = liquidation_price(i.proposal.side, q.bid, q.ask)
        favorable, adverse, risk_cash=self._excursions[oid]
        p=i.proposal
        observed_r=(1 if buy else -1)*(mark-entry)*p.quantity*p.multiplier*p.fx_to_account/risk_cash
        favorable=max(favorable,observed_r);adverse=max(adverse,-observed_r)
        self._excursions[oid]=(favorable,adverse,risk_cash)
        stopped, targeted = protection_crossings(p.side, q.bid, q.ask, stop=stop, target=i.target)
        # A clock alone never creates a fill. First observed quote at or
        # after deadline can settle; existing SL/TP keeps priority, including
        # adverse gaps. A timed exit uses the executable liquidation side.
        timed = deadline is not None and q.at>=deadline
        if stopped or targeted or timed:
            price = i.target if targeted and not stopped else mark
            reason = "stop_exit" if stopped else "target_exit" if targeted else "time_exit"
            net = self._book.settle(oid, q.at, price, self._cost)
            del self._positions[oid]
            del self._excursions[oid]
            self._events.append(Event(oid, reason,
                                      q.at, price, net, favorable_excursion_r=favorable, adverse_excursion_r=adverse))
            return
        self._book.mark(oid, q.at, mark, self._cost)
        # A widened quote can trigger existing protection, but it must not
        # cause a new ratchet. Never discard the mark or an existing exit.
        cap = self._max_spread
        if cap is None:
            cap = p.cost_and_gap_reserve/(p.quantity*p.multiplier*p.fx_to_account)
        if spread_exceeds(q, cap):
            return
        direction = 1 if buy else -1
        new = stop
        if i.breakeven_after and direction * (mark - entry) >= i.breakeven_after:
            # Mark already uses the executable side. Convert the explicit account
            # cost to price units without counting the spread a second time.
            p = i.proposal
            units = p.quantity * p.multiplier * p.fx_to_account
            net_level = entry + direction * (self._cost / units)
            # Never place a stop through the current quote. Keep gross protection
            # until the fee can be covered. A gap still settles at the actual mark.
            level = net_level if direction * (mark - net_level) > 0 else entry
            if level>0 and direction*(mark-level)>0:
                new = ratchet(new, level, direction)
        if i.trailing_distance:
            new = activated_trailing_stop(entry=entry, initial_stop=p.stop,
                    previous=new, mark=mark, direction=direction,
                    distance=i.trailing_distance, activation_distance=i.trailing_activation,
                    minimum_step=i.trailing_step)
        if new != stop:
            self._positions[oid] = (i, entry, new, deadline)
            self._events.append(Event(oid, "stop_updated", q.at, new))

    def on_quote(self, quote: Quote, *, instrument, venue):
        with self._lock:
            if (instrument, venue) != self._key or (self._last is not None and quote.at <= self._last):
                raise ValueError("wrong series or nonmonotonic quote")
            with self._book.quote_batch(quote.at):
                self._last = quote.at
                for position in tuple(self._positions.values()):
                    self._protect(*position, quote)
                for intent in tuple(self._pending.values()):
                    self._enter(intent, quote)

    @property
    def events(self):
        with self._lock:
            return tuple(self._events)
