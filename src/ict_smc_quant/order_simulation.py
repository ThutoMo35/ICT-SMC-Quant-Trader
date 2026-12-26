"""Conservative quote-based limit-order research simulation, no broker calls."""
from dataclasses import dataclass
from datetime import datetime
from math import isfinite, ulp

@dataclass(frozen=True)
class Quote:
    at: datetime
    bid: float
    ask: float
    def __post_init__(self):
        if self.at.utcoffset() is None or not all(isfinite(x) for x in (self.bid,self.ask)) or not 0<self.bid<=self.ask:
            raise ValueError("invalid quote")

def spread_exceeds(quote: Quote, cap: float) -> bool:
    """Allow one price ULP for subtraction at an exact spread boundary."""
    if not isfinite(cap) or cap < 0:
        raise ValueError("invalid spread limit")
    if cap == 0:
        return quote.ask > quote.bid
    return quote.ask - quote.bid > cap + ulp(quote.ask)


def simulate_limit(quotes, *, side, limit, submitted_at, expires_at, stop, target, max_spread):
    """Touch is only a hypothetical fill, not proof of liquidity or queue priority."""
    if side not in ("buy","sell") or any(t.utcoffset() is None for t in (submitted_at,expires_at)) or expires_at<=submitted_at:
        raise ValueError("invalid order")
    if not all(isfinite(x) and x>0 for x in (limit,stop,target,max_spread)):
        raise ValueError("invalid prices")
    if not (stop<limit<target if side=="buy" else target<limit<stop):
        raise ValueError("invalid protection")
    previous=None
    for q in quotes:
        if previous is not None and q.at<=previous:
            raise ValueError("quotes must be strictly chronological")
        previous=q.at
        if q.at<=submitted_at: continue
        if q.at>=expires_at: return ("expired",None)
        executable=q.ask if side=="buy" else q.bid
        exit_quote=q.bid if side=="buy" else q.ask
        if (exit_quote<=stop if side=="buy" else exit_quote>=stop):
            return ("invalidated",None)
        if spread_exceeds(q, max_spread): continue
        if (executable<=limit if side=="buy" else executable>=limit):
            return ("hypothetical_touch",limit)
    return ("unresolved",None)
