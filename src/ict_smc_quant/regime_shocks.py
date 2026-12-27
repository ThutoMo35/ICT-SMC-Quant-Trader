"""Research-only closed M15 regime diagnostics; no execution authorization."""
from datetime import timedelta
from math import isfinite, log
from statistics import median

def classify(bars, *, as_of):
    b=list(bars); step=timedelta(minutes=15)
    if not b or as_of.utcoffset() is None:
        raise ValueError("missing context")
    if len({(x.instrument,x.venue,x.timeframe) for x in b})!=1 or any(
        not x.is_closed or x.timestamp.utcoffset() is None or x.timestamp+step>as_of
        or str(x.timeframe).lower() not in ("15m","m15")
        or not all(isfinite(v) for v in (x.open,x.high,x.low,x.close))
        or not 0<x.low<=min(x.open,x.close)<=max(x.open,x.close)<=x.high for x in b):
        raise ValueError("invalid bars")
    if any(y.timestamp-x.timestamp!=step for x,y in zip(b,b[1:])):
        return dict(regime="data_discontinuity",entry_review_blocked=True,execution_authorized=False)
    if len(b)<22:
        return dict(regime="warmup",entry_review_blocked=True,execution_authorized=False)
    a=b[-21:-1]; x=b[-1]; prev=a[-1].close
    tr=[max(z.high-z.low,abs(z.high-y.close),abs(z.low-y.close)) for y,z in zip(b[-22:-2],a)]
    scale=median(tr)
    if scale<=0:
        return dict(regime="unresolved_volatility",entry_review_blocked=True,execution_authorized=False)
    hi=max(z.high for z in a); lo=min(z.low for z in a)
    path=sum(abs(z.close-y.close) for y,z in zip(a,a[1:]))
    efficiency=abs(a[-1].close-a[0].close)/path if path else 0.
    gap=(x.open-prev)/scale
    jump=(x.close-prev)/scale
    excursion=(x.low-prev)/scale
    peak=max(z.high for z in a)
    drawdown=x.low/peak-1
    crash=excursion<=-5 or (drawdown<=-.05 and excursion<=-2)
    shock=abs(jump)>=3 or max(x.high-prev,prev-x.low)>=5*scale
    gapped=abs(gap)>=1.5
    ranging=efficiency<=.3 and hi-lo<=8*scale
    breakout="up" if x.close>hi else "down" if x.close<lo else "none"
    regime="crash_proxy" if crash else "gap" if gapped else "jump" if shock else "range_breakout" if ranging and breakout!="none" else "range" if ranging else "directional_or_mixed"
    return dict(regime=regime,range_low=lo,range_high=hi,efficiency=efficiency,
        gap_atr=gap,jump_atr=jump,drawdown=drawdown,crash_proxy=crash,
        shock=shock,gap_detected=gapped,breakout=breakout,
        entry_review_blocked=crash or shock or gapped,
        available_at=(x.timestamp+step).isoformat(),execution_authorized=False)
