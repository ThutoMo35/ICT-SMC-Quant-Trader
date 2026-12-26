"""Research-only cup geometry; completed bars, no execution authorization."""
from datetime import timedelta
from math import isfinite

def detect_cups(bars, minutes=15, cup=30, handle=6):
    b=list(bars)
    if minutes<=0 or cup<12 or handle<3: raise ValueError("invalid configuration")
    if any(not x.is_closed for x in b): raise ValueError("closed bars required")
    if len({(x.instrument,x.venue,x.timeframe) for x in b})>1: raise ValueError("mixed series")
    step=timedelta(minutes=minutes)
    if any(y.timestamp-x.timestamp!=step for x,y in zip(b,b[1:])): raise ValueError("noncontiguous bars")
    if any(not all(isfinite(v) for v in (x.high,x.low,x.close)) or not 0<x.low<=x.close<=x.high for x in b): raise ValueError("invalid prices")
    if len(b)<cup+handle+1:return []
    a=b[-cup-handle-1:-handle-1]; h=b[-handle-1:-1]; last=b[-1]
    out=[]
    for d in (1,-1):
        p=[d*x.close for x in a]; q=[d*x.close for x in h]
        rim=(p[0]+p[-1])/2; bottom=min(p); depth=rim-bottom
        if depth<=0 or abs(p[0]-p[-1])>.2*depth:continue
        i=p.index(bottom)
        if not cup*.25<=i<=cup*.75:continue
        # Require multiple observations near the trough, not a single V spike.
        if sum(v<=bottom+.25*depth for v in p)<cup*.2:continue
        if min(q)<rim-.5*depth or min(q)>=rim-.05*depth:continue
        boundary=max(p[0],p[-1])
        out.append(dict(kind="cup_and_handle" if d==1 else "inverse_cup_and_handle",
            rim=d*boundary,depth=depth,handle_extreme=d*min(q),
            breakout=d*last.close>boundary,measured_target=d*(boundary+depth),
            available_at=(last.timestamp+step).isoformat(),instrument=last.instrument,
            venue=last.venue,timeframe=last.timeframe,version="cup-geometry-v1",
            execution_authorized=False))
    return out
