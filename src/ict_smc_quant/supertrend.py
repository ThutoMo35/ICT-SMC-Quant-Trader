"""Causal Wilder-ATR Supertrend, research evidence only."""
from math import isfinite
from .data_pipeline import completed_at

def supertrend(bars, issued_at, period=10, multiplier=3.0):
    if type(period) is not int or period<1 or not isfinite(multiplier) or multiplier<=0 or issued_at.utcoffset() is None:
        raise ValueError("invalid Supertrend configuration")
    data=list(bars)
    if not data or len({(b.instrument,b.venue,b.timeframe) for b in data})!=1:
        raise ValueError("one nonempty series required")
    if any(not b.is_closed or b.received_at>issued_at or completed_at(b)>issued_at or min(b.low,b.close,b.open)<=0 for b in data):
        raise ValueError("unavailable or invalid bar")
    if any(a.timestamp>=b.timestamp for a,b in zip(data,data[1:])):
        raise ValueError("chronology required")
    atr=None
    seed=0.0
    prev=None
    upper=lower=None
    direction=-1
    out=[]
    for i,b in enumerate(data):
        tr=max(b.high-b.low,abs(b.high-prev),abs(b.low-prev)) if prev is not None else b.high-b.low
        if i<period:
            seed+=tr
            if i==period-1: atr=seed/period
        else: atr=(atr*(period-1)+tr)/period
        if atr is None:
            out.append((None,None))
        else:
            mid=(b.high+b.low)/2
            u,l=mid+multiplier*atr,mid-multiplier*atr
            if upper is None:
                upper,lower=u,l
            else:
                upper=u if u<upper or prev>upper else upper
                lower=l if l>lower or prev<lower else lower
                if direction==-1 and b.close>upper: direction=1
                elif direction==1 and b.close<lower: direction=-1
            out.append((lower if direction==1 else upper,direction))
        prev=b.close
    return tuple(out)
