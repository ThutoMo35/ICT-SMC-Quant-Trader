"""Research-only entry features. No orders or risk authorization."""
from math import isfinite
from datetime import timedelta
from .scanner import scan_bars

def entry_context(bars, minutes=15):
    b=list(bars)
    if minutes<=0: raise ValueError("invalid interval")
    candidates=scan_bars(b)
    step=timedelta(minutes=minutes)
    by_time={}
    for c in candidates: by_time.setdefault(c.detected_at,[]).append(c)
    zones=[]; active=[]
    for x in b:
        for z in active[:]:
            if (z["direction"]=="bullish" and x.close<z["low"]) or (z["direction"]=="bearish" and x.close>z["high"]):
                zones.append({**z,"kind":"inverse_fvg","direction":"bearish" if z["direction"]=="bullish" else "bullish","available_at":(x.timestamp+step).isoformat(),"parent_id":z["source"]})
                active.remove(z)
        for c in by_time.get(x.timestamp,[]):
            if c.setup_type!="fvg_continuation": continue
            z=dict(kind="fvg",direction=c.direction,low=c.entry_zone_low,high=c.entry_zone_high,source=c.setup_id,available_at=(x.timestamp+step).isoformat())
            zones.append(z); active.append(z)
    return zones

def ote(low,high,direction):
    if not all(isfinite(v) for v in (low,high)) or not 0<low<high or direction not in ("bullish","bearish"): raise ValueError("invalid swing")
    return {str(r):high-r*(high-low) if direction=="bullish" else low+r*(high-low) for r in (.618,.705,.786)}

def stop_proposal(entry,invalidation,atr,spread,direction,atr_buffer=.25):
    if not all(isfinite(v) for v in (entry,invalidation,atr,spread,atr_buffer)) or min(entry,invalidation,atr)<=0 or min(spread,atr_buffer)<0: raise ValueError("invalid inputs")
    if direction not in ("bullish","bearish"): raise ValueError("invalid direction")
    d=1 if direction=="bullish" else -1
    if d*(entry-invalidation)<=0: raise ValueError("invalidation on wrong side")
    stop=invalidation-d*max(atr*atr_buffer,spread)
    if stop<=0: raise ValueError("invalid stop")
    return dict(stop=stop,distance=abs(entry-stop),execution_authorized=False)

def momentum(bars):
    b=list(bars)
    if not b: return {}
    if any(not x.is_closed for x in b): raise ValueError("closed bars required")
    def ema(values,n):
        a=sum(values[:n])/n; out=[a]
        for v in values[n:]:
            a+=(v-a)*2/(n+1); out.append(a)
        return out
    c=[x.close for x in b]; m=[(x.high+x.low)/2 for x in b]
    out={}
    if len(c)>=34:
        fast=ema(c,12)[14:]; slow=ema(c,26)
        line=[a-z for a,z in zip(fast,slow)]; signal=ema(line,9)[-1]
        out["macd"]=dict(line=line[-1],signal=signal,histogram=line[-1]-signal)
    for name,n,shift in (("jaw",13,8),("teeth",8,5),("lips",5,3)):
        if len(m)>=n+shift:
            a=sum(m[:n])/n
            for v in m[n:len(m)-shift]: a+=(v-a)/n
            out[name]=a
    return out


def causal_geometry(bars, *, as_of, radius=2, interval_minutes=15):
    """Confirmed pivots, median-line geometry and range context; advisory only."""
    b=list(bars)
    if not isinstance(radius,int) or not 1<=radius<=20 or interval_minutes<=0:
        raise ValueError("invalid geometry parameters")
    step=timedelta(minutes=interval_minutes)
    for i,x in enumerate(b):
        if (not x.is_closed or not x.timestamp+step<=x.received_at<=as_of
            or not all(isfinite(v) for v in (x.open,x.high,x.low,x.close))
            or not 0<x.low<=min(x.open,x.close)<=max(x.open,x.close)<=x.high
            or (i and ((x.instrument,x.venue,x.timeframe)!=(b[0].instrument,b[0].venue,b[0].timeframe)
                       or x.timestamp!=b[i-1].timestamp+step))):
            raise ValueError("invalid or unavailable bars")
    pivots=[]
    for i in range(radius,len(b)-radius):
        neighbors=b[i-radius:i]+b[i+1:i+radius+1]
        high=all(b[i].high>x.high for x in neighbors)
        low=all(b[i].low<x.low for x in neighbors)
        if high==low: continue
        p=(i,b[i].high if high else b[i].low,"high" if high else "low")
        if pivots and pivots[-1][2]==p[2]:
            if (p[1]>pivots[-1][1] if high else p[1]<pivots[-1][1]): pivots[-1]=p
        else: pivots.append(p)
    out={"execution_authorized":False,"pivots":pivots,"pitchfork":None,"range":None}
    if len(pivots)>=2:
        lo,hi=sorted([pivots[-2][1],pivots[-1][1]])
        if lo<hi:
            mid=(lo+hi)/2
            out["range"]={"low":lo,"high":hi,"equilibrium":mid,
                          "location":"premium" if b[-1].close>mid else "discount" if b[-1].close<mid else "equilibrium"}
    if len(pivots)>=3:
        a,c,d=pivots[-3:]
        slope=((c[1]+d[1])/2-a[1])/((c[0]+d[0])/2-a[0])
        median=a[1]+slope*(len(b)-1-a[0])
        offset=abs(c[1]-(a[1]+slope*(c[0]-a[0])))
        out["pitchfork"]={"median":median,"upper":median+offset,"lower":median-offset,"slope_per_bar":slope}
    return out
