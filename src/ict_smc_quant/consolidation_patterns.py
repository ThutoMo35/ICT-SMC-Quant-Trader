"""Shadow pattern hypotheses from confirmed pivots, not execution signals."""
from math import isfinite
from datetime import timedelta

def detect(bars, minutes=15, window=20, pivot=2):
    b=list(bars)
    if minutes<=0 or pivot<1 or window<2*pivot+5: raise ValueError("invalid configuration")
    if any(not x.is_closed for x in b): raise ValueError("closed bars required")
    if len({(x.instrument,x.venue,x.timeframe) for x in b})>1: raise ValueError("mixed series")
    step=timedelta(minutes=minutes)
    if any(y.timestamp-x.timestamp!=step for x,y in zip(b,b[1:])): raise ValueError("noncontiguous bars")
    if any(not all(isfinite(v) for v in (x.high,x.low,x.close)) or not 0<x.low<=x.close<=x.high for x in b): raise ValueError("invalid prices")
    if len(b)<window+6: return None
    a=b[-window-1:-1]; last=b[-1]
    def fit(points):
        n=len(points)
        if n<2:return None
        mx=sum(x for x,y in points)/n; my=sum(y for x,y in points)/n
        slope=sum((x-mx)*(y-my) for x,y in points)/sum((x-mx)**2 for x,y in points)
        return slope,my-slope*mx
    highs=[]; lows=[]
    for i in range(pivot,len(a)-pivot):
        neighbors=a[i-pivot:i]+a[i+1:i+pivot+1]
        if all(a[i].high>x.high for x in neighbors): highs.append((i,a[i].high))
        if all(a[i].low<x.low for x in neighbors): lows.append((i,a[i].low))
    u,l=fit(highs),fit(lows)
    if u is None or l is None:return None
    us,ui=u; ls,li=l
    width0=ui-li; width1=ui+us*window-li-ls*window
    if min(width0,width1)<=0:return None
    atr=sum(x.high-x.low for x in a)/window
    if atr<=0:return None
    pole=a[0].close-b[-window-6].close
    eps=.05*atr
    converging=width1<.8*width0
    kind=None
    if converging and us>eps and ls>us:kind="rising_wedge"
    elif converging and ls<-eps and us<ls:kind="falling_wedge"
    elif converging and us<-eps and ls>eps and abs(pole)>=2*atr:kind="bullish_pennant" if pole>0 else "bearish_pennant"
    elif abs(us-ls)<=eps and abs(pole)>=2*atr:
        if pole>0 and us<-eps and ls<-eps:kind="bullish_flag"
        elif pole<0 and us>eps and ls>eps:kind="bearish_flag"
    if kind is None:return None
    upper=ui+us*window; lower=li+ls*window
    return dict(kind=kind,upper=upper,lower=lower,upper_slope=us,lower_slope=ls,
        breakout="up" if last.close>upper else "down" if last.close<lower else "none",
        available_at=(last.timestamp+step).isoformat(),instrument=last.instrument,venue=last.venue,
        timeframe=last.timeframe,pivot_counts=[len(highs),len(lows)],version="geometry-v1",
        execution_authorized=False)
