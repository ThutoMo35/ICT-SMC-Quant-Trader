"""Research-only entry features. No orders or risk authorization."""
from math import isfinite
from datetime import datetime, timedelta

def entry_context(bars, minutes=15, *, as_of=None, max_age=96):
    """Point-in-time FVG/OB lifecycle; conservative OHLC proxies, never orders.

    A true three-bar non-overlap must follow displacement in the middle bar
    measured against the preceding 14 true ranges. A block additionally
    requires a close through the prior ten-bar range, and a recent last
    opposite candle that has not already been breached. Touch, full fill,
    invalidation and expiry are distinct; no automatic inverse trade.
    """
    from hashlib import sha256
    from .data_pipeline import timeframe_seconds
    b=list(bars)
    if type(minutes) is not int or minutes<=0 or type(max_age) is not int or max_age<1:
        raise ValueError("invalid interval")
    if not b:return []
    step=timedelta(minutes=minutes)
    if as_of is None:as_of=max(max(x.received_at,x.timestamp+step) for x in b)
    if as_of.utcoffset()!=timedelta(0):raise ValueError("UTC decision required")
    if len({(x.instrument,x.venue,x.timeframe) for x in b})!=1 or any(timeframe_seconds(x.timeframe)!=minutes*60 for x in b):
        raise ValueError("mixed series")
    if any(y.timestamp<=x.timestamp for x,y in zip(b,b[1:])):raise ValueError("nonmonotonic bars")
    b=[x for x in b if x.is_closed and x.timestamp+step<=as_of and x.received_at<=as_of]
    if any(x.received_at<x.timestamp+step or not all(isfinite(v) and v>0 for v in (x.open,x.high,x.low,x.close)) for x in b):
        raise ValueError("invalid receipt or prices")
    if any(y.timestamp-x.timestamp!=step for x,y in zip(b,b[1:])):raise ValueError("discontinuous bars")
    if not b:return []
    ranges=[max(x.high-x.low,abs(x.high-b[i-1].close),abs(x.low-b[i-1].close)) if i else x.high-x.low for i,x in enumerate(b)]
    zones=[];active=[];block_origins=set()
    def create(kind,d,low,high,i,origin,atr,extra):
        available=max(max(x.received_at,x.timestamp+step) for x in b[max(0,i-15):i+1])
        key="|".join((b[i].instrument,b[i].venue,b[i].timeframe,kind,d,b[origin].timestamp.isoformat(),b[i].timestamp.isoformat()))
        z=dict(kind=kind,direction=d,low=low,high=high,remaining_low=low,remaining_high=high,
               source=sha256(key.encode()).hexdigest()[:24],rule_version="validated-zones-v1",available_at=available.isoformat(),
               origin=b[origin].timestamp.isoformat(),confirmed_at=b[i].timestamp.isoformat(),
               status="fresh",touch_count=0,penetration=0.0,atr=atr,execution_authorized=False,
               updated_at=available.isoformat(),**extra)
        zones.append(z);active.append((i,z))
    for i,x in enumerate(b):
        for born,z in active[:]:
            if i-born>max_age:
                z["status"]="expired";z["updated_at"]=max(x.received_at,datetime.fromisoformat(z["updated_at"])).isoformat();active.remove((born,z));continue
            lo,hi=z["low"],z["high"];bull=z["direction"]=="bullish"
            if (bull and x.low<lo) or (not bull and x.high>hi):
                z["status"]="invalidated";z["invalidated_by"]=x.timestamp.isoformat();z["updated_at"]=max(x.received_at,datetime.fromisoformat(z["updated_at"])).isoformat()
                z["close_breach"]=x.close<lo if bull else x.close>hi
                if z["kind"]=="fvg" and z["close_breach"]:
                    z["inverse_watch_direction"]="bearish" if bull else "bullish"
                active.remove((born,z));continue
            if x.low<=hi and x.high>=lo:
                z["touch_count"]+=1
                z["updated_at"]=max(x.received_at,datetime.fromisoformat(z["updated_at"])).isoformat()
                pen=(hi-max(lo,x.low))/(hi-lo) if bull else (min(hi,x.high)-lo)/(hi-lo)
                z["penetration"]=max(z["penetration"],pen)
                if bull:z["remaining_high"]=hi-z["penetration"]*(hi-lo)
                else:z["remaining_low"]=lo+z["penetration"]*(hi-lo)
                if z["penetration"]>=1:
                    z["status"]="mitigated";active.remove((born,z))
                else:z["status"]="touched"
        if i<15:continue
        a,m=b[i-2],b[i-1]
        atr=sum(ranges[i-15:i-1])/14
        if atr<=0:continue
        d="bullish" if m.close>m.open else "bearish"
        sign=1 if d=="bullish" else -1
        if abs(m.close-m.open)<.8*atr:continue
        lo,hi=(a.high,x.low) if sign==1 else (x.high,a.low)
        if hi-lo<.1*atr or m.low>lo or m.high<hi:continue
        if (sign==1 and m.close<hi) or (sign==-1 and m.close>lo):continue
        prior=b[i-11:i-1]
        level=max(y.high for y in prior) if sign==1 else min(y.low for y in prior)
        broke=sign*(max(m.close,x.close) if sign==1 else min(m.close,x.close))-sign*level>0
        create("fvg",d,lo,hi,i,i-2,atr,dict(displacement_atr=abs(m.close-m.open)/atr,structure_break=broke))
        if not broke:continue
        j=next((j for j in range(i-2,max(-1,i-7),-1) if sign*(b[j].close-b[j].open)<0),None)
        if j is None or (j,d) in block_origins:continue
        block=b[j]
        if block.high<=block.low:continue
        if any(y.low<block.low if sign==1 else y.high>block.high for y in b[j+1:i+1]):continue
        block_origins.add((j,d))
        create("order_block",d,block.low,block.high,i,j,atr,
               dict(displacement_atr=abs(m.close-m.open)/atr,structure_break=True,break_level=level,
                    confirming_fvg=zones[-1]["source"]))
    return zones


def validate_zone_entry(zones, *, side, entry, stop):
    """Only a fresh/partially touched unfilled zone with a protective stop qualifies.

    This is a structural check, not evidence of positive expectancy or approval.
    """
    if side not in ("buy","sell") or not all(isfinite(v) and v>0 for v in (entry,stop)):
        raise ValueError("invalid proposal")
    direction="bullish" if side=="buy" else "bearish"
    matches=[z["source"] for z in zones if z["status"] in ("fresh","touched") and z["direction"]==direction
             and z["remaining_low"]<=entry<=z["remaining_high"]
             and (stop<z["low"] if side=="buy" else stop>z["high"])]
    return dict(status="qualified" if matches else "abstain",matching_zone_ids=matches,execution_authorized=False)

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


def premium_discount_context(highs, lows, zones, *, trend, close):
    """Confirmed swing dealing range and active PD-array location.

    highs/lows come from the existing confirmed pivot detector, with indexes
    in chronological closed history. No new swing, OB or FVG detector.
    A range can be mapped with neutral structure, but cannot qualify entry.
    """
    result=dict(status="unavailable",trend=trend,arrays=[],execution_authorized=False)
    if trend not in (-1,0,1) or not isfinite(close) or close<=0:
        return result
    try:
        highs=list(highs);lows=list(lows)
        if not highs or not lows or any(not isfinite(p) or p<=0 or type(i) is not int or i<0 for i,p in highs+lows):
            return result
        if any(a[0]>=b[0] for seq in (highs,lows) for a,b in zip(seq,seq[1:])):
            return result
        if highs[-1][0]==lows[-1][0] and trend==0:
            return dict(result,status="ambiguous_swing")
        # Directional dealing range: last completed directional swing leg.
        leg=trend or (1 if highs[-1][0]>lows[-1][0] else -1)
        if leg==1:
            hi_i,hi=highs[-1]
            prior=[x for x in lows if x[0]<hi_i]
            if not prior:return result
            lo_i,lo=prior[-1]
            breached=any(i>hi_i and p<lo for i,p in lows)
        else:
            lo_i,lo=lows[-1];prior=[x for x in highs if x[0]<lo_i]
            if not prior:return result
            hi_i,hi=prior[-1]
            breached=any(i>lo_i and p>hi for i,p in highs)
        if not 0<lo<hi:return result
        eq=(hi+lo)/2
        def loc(a,b):
            if a<lo or b>hi:return "outside_range"
            if b<eq:return "discount"
            if a>eq:return "premium"
            if a==b==eq:return "equilibrium"
            return "cross_equilibrium"
        price_zone="outside_range" if not lo<=close<=hi else "discount" if close<eq else "premium" if close>eq else "equilibrium"
        arrays=[]
        for z in zones:
            if z.get("kind") not in ("fvg","order_block") or z.get("status") not in ("fresh","touched"):
                continue
            a,b=z["remaining_low"],z["remaining_high"]
            if not all(isfinite(x) for x in (a,b)) or not 0<a<=b:continue
            arrays.append(dict(source=z["source"],kind=z["kind"],direction=z["direction"],
                               low=a,high=b,status=z["status"],location=loc(a,b)))
        return dict(result,status="range_broken" if breached or price_zone=="outside_range" else "mapped",
            low=lo,high=hi,equilibrium=eq,low_pivot_index=lo_i,high_pivot_index=hi_i,
            discount=[lo,eq],premium=[eq,hi],leg_direction="bullish" if leg==1 else "bearish",
            price_location=price_zone,relative_position=(close-lo)/(hi-lo),
            bullish_ote=ote(lo,hi,"bullish"),bearish_ote=ote(lo,hi,"bearish"),arrays=arrays)
    except (ValueError,TypeError,KeyError,IndexError,OverflowError):
        return result


def validate_pd_entry(context,zones,*,side,entry,stop,require_ote=False):
    """Qualify only like-direction valid PD arrays with correct structural stop."""
    result=dict(status="abstain",reason="pd_range_unqualified",matching_zone_ids=[],
                execution_authorized=False)
    if side not in ("buy","sell") or not all(isfinite(x) and x>0 for x in (entry,stop)):
        return result
    if context.get("status")!="mapped":
        return result
    d=1 if side=="buy" else -1;direction="bullish" if d==1 else "bearish"
    half="discount" if d==1 else "premium"
    if context.get("trend")!=d or context.get("leg_direction")!=direction:
        return dict(result,reason="pd_bias_unqualified")
    lo,eq,hi=context["low"],context["equilibrium"],context["high"]
    if not (lo<=entry<eq if d==1 else eq<entry<=hi):
        return dict(result,reason="wrong_dealing_range_half")
    if require_ote:
        values=list(context["bullish_ote" if d==1 else "bearish_ote"].values())
        if not min(values)<=entry<=max(values):
            return dict(result,reason="outside_ote")
    existing=validate_zone_entry(zones,side=side,entry=entry,stop=stop)
    matching=set(existing["matching_zone_ids"])
    matching&={z["source"] for z in context["arrays"] if z["location"]==half and z["direction"]==direction}
    return dict(result,status="qualified" if matching else "abstain",
                reason="matching_active_pd_array" if matching else "no_matching_active_pd_array",
                matching_zone_ids=sorted(matching))
