"""Risk-gated quote-driven execution prototype. No broker calls."""
from dataclasses import dataclass
from datetime import datetime
from threading import RLock
from math import isfinite
from .reservations import ReservationBook
from .risk_boundary import Proposal
from .order_simulation import Quote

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

@dataclass(frozen=True)
class Event:
    order_id: str
    state: str
    at: datetime
    price: float | None = None

class ExecutionEngine:
    """Full-fill hypothetical simulation, one instrument/venue per engine.
    Filled risk stays reserved even after exit until reconciliation exists.
    """
    def __init__(self, book: ReservationBook, instrument, venue):
        # The account coordinator owns one book shared across every instrument.
        if not isinstance(book, ReservationBook):
            raise TypeError("account-level reservation book required")
        self._book=book
        self._key=(instrument,venue)
        self._lock=RLock()
        self._orders={}
        self._events=[]
        self._last=None
    def submit(self, intent, now):
        with self._lock:
            p=intent.proposal
            if (intent.instrument,intent.venue)!=self._key or not intent.strategy_version or not intent.evidence_id:
                return ("invalid_identity",)
            if intent.kind not in ("market","limit") or intent.submitted_at!=now or intent.expires_at.utcoffset() is None or now.utcoffset() is None or intent.expires_at<=now or (self._last is not None and now<self._last):
                return ("invalid_order",)
            if not isfinite(intent.target) or intent.target<=0 or not (intent.target>p.entry if p.side=="buy" else intent.target<p.entry):
                return ("invalid_target",)
            reasons=self._book.reserve(intent.order_id,p,now)
            if not reasons:
                self._orders[intent.order_id]=(intent,"pending")
                self._events.append(Event(intent.order_id,"pending",now))
            return reasons
    def on_quote(self, quote: Quote, *, instrument, venue):
        with self._lock:
            if (instrument,venue)!=self._key or (self._last is not None and quote.at<=self._last):
                raise ValueError("wrong series or nonmonotonic quote")
            self._last=quote.at
            for oid,(i,state) in list(self._orders.items()):
                p=i.proposal
                if quote.at<=i.submitted_at: continue
                buy=p.side=="buy"
                entry=quote.ask if buy else quote.bid
                exit=quote.bid if buy else quote.ask
                stopped=exit<=p.stop if buy else exit>=p.stop
                targeted=exit>=i.target if buy else exit<=i.target
                if state=="pending":
                    if quote.at>=i.expires_at or stopped or targeted:
                        state="expired" if quote.at>=i.expires_at else "cancelled"
                        self._book.transition(oid,state)
                        self._events.append(Event(oid,state,quote.at))
                    elif entry<=p.entry if buy else entry>=p.entry:
                        self._book.transition(oid,"filled")
                        state="filled"
                        self._events.append(Event(oid,"hypothetical_fill",quote.at,p.entry))
                    elif i.kind=="market":
                        self._book.transition(oid,"cancelled")
                        state="cancelled"
                        self._events.append(Event(oid,state,quote.at))
                elif state=="filled" and (stopped or targeted):
                    state="closed"
                    self._events.append(Event(oid,"stop_exit" if stopped else "target_exit",quote.at,exit if stopped else i.target))
                self._orders[oid]=(i,state)
    @property
    def events(self):
        with self._lock: return tuple(self._events)
