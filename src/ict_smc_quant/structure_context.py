"""Closed-bar shadow structure context; liquidity levels are proxies, not observed stops."""
from math import isfinite
from datetime import timedelta
from .scanner import scan_bars

def structure(bars, *, as_of, pivot=2, window=40):
    b=list(bars)
    step=timedelta(minutes=15)
    if pivot<1 or window<2*pivot+5 or not b or as_of.utcoffset() is None:
        raise ValueError("invalid context")
    if any(not x.is_closed or x.timestamp.utcoffset() is None or x.timestamp+step>as_of
           or str(x.timeframe).lower() not in ("15m","m15")
           or not all(isfinite(v) for v in (x.open,x.high,x.low,x.close))
           or not 0<x.low<=min(x.open,x.close)<=max(x.open,x.close)<=x.high for x in b):
        raise ValueError("invalid bars")
    if len({(x.instrument,x.venue,x.timeframe) for x in b})!=1 or any(y.timestamp-x.timestamp!=step for x,y in zip(b,b[1:])):
        raise ValueError("mixed or discontinuous bars")
    if len(b)<window+1: return {"status":"warmup","execution_authorized":False}
    a=b[-window-1:-1]; last=b[-1]
    atr=sum(max(x.high-x.low,abs(x.high-y.close),abs(x.low-y.close)) for y,x in zip(a[-15:-1],a[-14:]))/14
    hi=max(x.high for x in a); lo=min(x.low for x in a)
    highs=[]; lows=[]
    for i in range(pivot,len(a)-pivot):
        neighbors=a[i-pivot:i]+a[i+1:i+pivot+1]
        if all(a[i].high>x.high for x in neighbors): highs.append((i,a[i].high))
        if all(a[i].low<x.low for x in neighbors): lows.append((i,a[i].low))
    trend=0
    if len(highs)>=2 and len(lows)>=2:
        trend=1 if highs[-1][1]>highs[-2][1] and lows[-1][1]>lows[-2][1] else -1 if highs[-1][1]<highs[-2][1] and lows[-1][1]<lows[-2][1] else 0
    pools=[]
    for side,points in (("buy_side",highs),("sell_side",lows)):
        for i,(_,p) in enumerate(points):
            for _,q in points[i+1:]:
                if abs(p-q)<=.1*atr:
                    pools.append(dict(side=side,level=(p+q)/2,kind="equal_swing_proxy"))
    up=bool(highs and a[-1].close<=highs[-1][1]<last.close)
    down=bool(lows and a[-1].close>=lows[-1][1]>last.close)
    shift="bullish_choch" if up and trend==-1 else "bearish_choch" if down and trend==1 else "bullish_bos" if up and trend==1 else "bearish_bos" if down and trend==-1 else None
    qm=None
    if len(highs)>=2 and len(lows)>=2:
        h1,h2=highs[-2:]; l1,l2=lows[-2:]
        if h1[0]<l1[0]<h2[0]<l2[0] and h2[1]>h1[1] and l2[1]<l1[1] and abs(last.high-h1[1])<=.25*atr and last.close<h1[1]:
            qm="bearish_quasimodo_proxy"
        if l1[0]<h1[0]<l2[0]<h2[0] and l2[1]<l1[1] and h2[1]>h1[1] and abs(last.low-l1[1])<=.25*atr and last.close>l1[1]:
            qm="bullish_quasimodo_proxy"
    candidates=[c for c in scan_bars(b) if c.detected_at==last.timestamp]
    blocks=[]
    for c in candidates:
        if c.setup_type!="bos_continuation": continue
        d=1 if c.direction=="bullish" else -1
        if abs(last.close-last.open)<.8*atr or d*(last.close-last.open)<=0: continue
        opposite=next((x for x in reversed(a[-10:]) if d*(x.close-x.open)<0),None)
        if opposite: blocks.append(dict(direction=c.direction,low=opposite.low,high=opposite.high,kind="order_block_proxy",source=c.setup_id))
    return dict(status="shadow",available_at=(last.timestamp+step).isoformat(),trend=trend,structure_shift=shift,
        quasimodo=qm,liquidity_pools=pools,external_high=hi,external_low=lo,
        resistance=[p for _,p in highs],support=[p for _,p in lows],
        suspected_stop_hunt_up=last.high>hi>last.close,suspected_stop_hunt_down=last.low<lo<last.close,
        range_state="breakout_up" if last.close>hi else "breakout_down" if last.close<lo else "inside",
        range_position=(last.close-lo)/(hi-lo) if hi>lo else None,atr=atr,order_blocks=blocks,
        scanner_evidence=[dict(id=c.setup_id,kind=c.setup_type,direction=c.direction) for c in candidates],
        execution_authorized=False)
