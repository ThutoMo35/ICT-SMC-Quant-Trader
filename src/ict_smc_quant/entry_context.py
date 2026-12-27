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
