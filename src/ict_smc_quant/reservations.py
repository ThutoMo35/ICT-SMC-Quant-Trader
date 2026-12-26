"""Atomic in-process simulation reservations. No broker access."""
from dataclasses import replace
from threading import RLock
from .risk_boundary import evaluate

class ReservationBook:
    def __init__(self, snapshot, limits):
        self._snapshot=snapshot
        self._limits=limits
        self._lock=RLock()
        self._orders={}
    def reserve(self, order_id, proposal, now):
        with self._lock:
            if not isinstance(order_id,str) or not order_id.strip():
                return ("invalid_id",)
            if order_id in self._orders:
                return ("duplicate_order",)
            reasons=evaluate(proposal,self._snapshot,self._limits,now,mode="simulation")
            if reasons: return reasons
            loss=abs(proposal.entry-proposal.stop)*proposal.quantity*proposal.multiplier*proposal.fx_to_account+proposal.cost_and_gap_reserve
            notional=proposal.entry*proposal.quantity*proposal.multiplier*proposal.fx_to_account
            self._snapshot=replace(self._snapshot,reserved_loss=self._snapshot.reserved_loss+loss,gross_notional=self._snapshot.gross_notional+notional,free_margin=self._snapshot.free_margin-proposal.required_margin)
            self._orders[order_id]=(proposal,loss,notional,"pending")
            return ()
    def transition(self, order_id, state):
        with self._lock:
            p,loss,notional,old=self._orders[order_id]
            if old!="pending" or state not in ("filled","cancelled","expired"):
                raise ValueError("invalid transition")
            if state!="filled":
                self._snapshot=replace(self._snapshot,reserved_loss=max(0,self._snapshot.reserved_loss-loss),gross_notional=max(0,self._snapshot.gross_notional-notional),free_margin=self._snapshot.free_margin+p.required_margin)
            self._orders[order_id]=(p,loss,notional,state)
    @property
    def snapshot(self):
        with self._lock: return self._snapshot
