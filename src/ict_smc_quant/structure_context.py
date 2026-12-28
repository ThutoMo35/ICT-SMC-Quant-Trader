"""Closed-bar shadow structure context; liquidity levels are proxies, not observed stops."""
from math import isfinite
from datetime import timedelta
from .scanner import scan_bars
from .entry_context import entry_context
from .data_pipeline import timeframe_seconds, completed_at, aggregate_closed_utc

def structure(bars, *, as_of, pivot=2, window=40, timeframe="15m"):
    b=list(bars)
    step=timedelta(seconds=timeframe_seconds(timeframe))
    if pivot<1 or window<2*pivot+5 or not b or as_of.utcoffset() is None:
        raise ValueError("invalid context")
    if any(not x.is_closed or x.timestamp.utcoffset() is None or x.timestamp+step>as_of
           or x.received_at<x.timestamp+step or x.received_at>as_of
           or timeframe_seconds(x.timeframe)!=timeframe_seconds(timeframe)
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
    zones=entry_context(b,minutes=int(step.total_seconds()/60),as_of=as_of)
    active=[z for z in zones if z["status"] in ("fresh","touched")]
    blocks=[z for z in active if z["kind"]=="order_block"]
    labels=[]
    stamp=max(x.received_at for x in b).isoformat()
    def label(code,description,**fields):
        labels.append(dict(code=code,description=description,available_at=stamp,
                           timeframe=timeframe,kind="mechanical_proxy",execution_authorized=False,**fields))
    for points,positive,negative,equal in ((highs,"HH","LH","EQH"),(lows,"HL","LL","EQL")):
        for (j,p),(k,q) in zip(points,points[1:]):
            code=equal if abs(p-q)<=.1*atr else positive if q>p else negative
            meaning={"HH":"Higher high","LH":"Lower high","HL":"Higher low","LL":"Lower low",
                     "EQH":"Approximately equal highs","EQL":"Approximately equal lows"}[code]
            label(code,meaning,level=q,prior_level=p,pivot_at=a[k].timestamp.isoformat())
    if shift:
        code="CHoCH" if "choch" in shift else "BOS"
        label(code,"Close beyond confirmed swing against prior trend" if code=="CHoCH" else "Close beyond confirmed swing with prior trend",direction=shift.split("_")[0])
        if code=="CHoCH" and abs(last.close-last.open)>=.8*atr and ((last.close>last.open)==up):
            label("MSS","Displacement-confirmed structural shift proxy",direction=shift.split("_")[0])
    if qm:label("QM","Quasimodo retest geometry proxy",direction=qm.split("_")[0])
    label("ERL","External range liquidity proxy",low=lo,high=hi)
    inner=a[-5:]
    label("IRL","Nested internal range liquidity proxy",low=min(x.low for x in inner),high=max(x.high for x in inner))
    for pool in pools:
        label("BSL" if pool["side"]=="buy_side" else "SSL","Equal-swing liquidity pool proxy; stops not observed",level=pool["level"])
    if highs:label("BSL","Latest confirmed swing high; possible buy-side liquidity",level=highs[-1][1])
    if lows:label("SSL","Latest confirmed swing low; possible sell-side liquidity",level=lows[-1][1])
    if last.high>hi>last.close:label("BSL_SWEEP","External high taken and close reclaimed below",level=hi)
    if last.low<lo<last.close:label("SSL_SWEEP","External low taken and close reclaimed above",level=lo)
    if hi>lo:
        mid=(hi+lo)/2
        label("EQ","Dealing-range midpoint",level=mid)
        label("PREMIUM" if last.close>mid else "DISCOUNT" if last.close<mid else "EQ_PRICE",
              "Price location relative to dealing-range midpoint",low=lo,high=hi)
        if trend:
            from .entry_context import ote
            label("OTE","Fibonacci retracement zone proxy; not a trade signal",levels=ote(lo,hi,"bullish" if trend>0 else "bearish"))
    for z in active:
        label("OB" if z["kind"]=="order_block" else "FVG",
              "Displacement and structure confirmed order-block proxy" if z["kind"]=="order_block" else "Displacement-confirmed unfilled three-candle imbalance",
              low=z["remaining_low"],high=z["remaining_high"],direction=z["direction"],status=z["status"],source=z["source"])
    for c in candidates:
        if c.setup_type in ("erl_sweep_reversal","irl_sweep_reversal"):
            label("ERL_SWEEP" if c.setup_type.startswith("erl") else "IRL_SWEEP",
                  "Rolling range sweep and close reclaim proxy",level=c.reference_level,direction=c.direction,source=c.setup_id)
        elif c.setup_type=="bos_continuation":
            label("BOS_RANGE_PROXY","Close beyond the prior rolling range; separate from swing-confirmed BOS",level=c.reference_level,direction=c.direction,source=c.setup_id)
        elif c.setup_type=="fvg_continuation":
            label("FVG_CANDIDATE","Baseline gap recognition; must pass separate validated-zone rules",direction=c.direction,source=c.setup_id)
        if c.setup_type=="cisd_displacement_proxy":
            label("CISD","Change in state of delivery displacement proxy",direction=c.direction,source=c.setup_id)

    return dict(status="shadow",available_at=stamp,trend=trend,structure_shift=shift,
        quasimodo=qm,liquidity_pools=pools,external_high=hi,external_low=lo,
        resistance=[p for _,p in highs],support=[p for _,p in lows],
        suspected_stop_hunt_up=last.high>hi>last.close,suspected_stop_hunt_down=last.low<lo<last.close,
        range_state="breakout_up" if last.close>hi else "breakout_down" if last.close<lo else "inside",
        range_position=(last.close-lo)/(hi-lo) if hi>lo else None,atr=atr,order_blocks=blocks,
        market_structure_labels=labels,label_schema="ict-smc-descriptors-v1",
        scanner_evidence=[dict(id=c.setup_id,kind=c.setup_type,direction=c.direction) for c in candidates],
        execution_authorized=False)


CONTINUOUS_UTC_VENUES={"BINANCE_FUTURES_USDM"}

def top_down_context(m15, *, as_of, higher_timeframes=None, utc_continuous=None):
    """D1 → H4 → H1 structure with M15 trigger, causal and advisory.

    Higher-timeframe native bars must match venue and instrument. Continuous
    Binance USD-M can derive UTC-aligned complete buckets from M15. Other
    venues must provide verified native timeframe bars; session gaps are not
    silently ignored. Trend is a confirmed swing proxy, not a probability.
    """
    bars=list(m15)
    if as_of.utcoffset()!=timedelta(0) or not bars:
        raise ValueError("UTC decision and M15 context required")
    key=(bars[0].instrument,bars[0].venue)
    if any((b.instrument,b.venue)!=key or timeframe_seconds(b.timeframe)!=900 for b in bars) or any(a.timestamp>=b.timestamp for a,b in zip(bars,bars[1:])):
        raise ValueError("mixed or nonmonotonic M15 series")
    if utc_continuous is None:utc_continuous=key[1] in CONTINUOUS_UTC_VENUES
    supplied=higher_timeframes or {}
    result=dict(rule_version="top-down-shadow-v1",as_of=as_of.isoformat(),instrument=key[0],venue=key[1],
                status="abstain",reason="missing_or_neutral_context",direction=None,timeframes={},
                execution_authorized=False,broker_calendar_verified=False)
    def observation(data,tf,source):
        seconds=timeframe_seconds(tf);step=timedelta(seconds=seconds);data=list(data)
        if any((b.instrument,b.venue)!=key or timeframe_seconds(b.timeframe)!=seconds for b in data):
            raise ValueError("mixed or wrong timeframe")
        if any(a.timestamp>=b.timestamp for a,b in zip(data,data[1:])):raise ValueError("nonmonotonic timeframe")
        eligible=[b for b in data if b.is_closed and completed_at(b)<=as_of and b.received_at<=as_of]
        if any(b.received_at<completed_at(b) for b in eligible):raise ValueError("premature receipt")
        if not eligible:return dict(status="unavailable",source=source)
        latest=eligible[-1]
        base=dict(source=source,closed_bars=len(eligible),last_open=latest.timestamp.isoformat(),
                  available_at=latest.received_at.isoformat())
        if completed_at(latest)+step<=as_of:return dict(base,status="stale")
        # Require a contiguous trailing structure window, never bridge a gap.
        tail=eligible[-41:]
        if len(tail)<41:return dict(base,status="warmup")
        if any(b.timestamp-a.timestamp!=step for a,b in zip(tail,tail[1:])):return dict(base,status="discontinuous")
        x=structure(tail,as_of=as_of,timeframe=tf)
        trend=x.get("trend",0)
        shift=x.get("structure_shift")
        conflicting_shift=bool(trend and shift and ((trend>0 and shift.startswith("bearish")) or (trend<0 and shift.startswith("bullish"))))
        return dict(base,status="shadow",trend=trend,structure_shift=shift,conflicting_shift=conflicting_shift,
                    external_high=x.get("external_high"), external_low=x.get("external_low"),
                    range_state=x.get("range_state"),range_position=x.get("range_position"),
                    market_structure_labels=x.get("market_structure_labels",[]))
    for tf in ("D1","H4","H1"):
        if tf in supplied:
            values=supplied[tf];source="native"
        elif utc_continuous:
            values=aggregate_closed_utc(bars,tf,as_of=as_of);source="strict_utc_aggregate"
        else:
            values=[];source="native_timeframe_required"
        result["timeframes"][tf]=observation(values,tf,source)
    result["timeframes"]["M15"]=observation(bars,"M15","native_closed_m15")
    eligible=[b for b in bars if b.is_closed and completed_at(b)<=as_of and b.received_at<=as_of]
    if not eligible:return result
    tail=eligible[-41:]
    if len(tail)>=21 and all(b.timestamp-a.timestamp==timedelta(minutes=15) for a,b in zip(tail,tail[1:])):
        candidates=[c for c in scan_bars(tail) if c.detected_at==tail[-1].timestamp]
    else:candidates=[]
    if len(tail)>=21 and result["timeframes"]["M15"].get("status")=="shadow":
        from .strategy_overlay import map_overlays
        overlays=map_overlays(tail)
        for e in overlays:
            if e["kind"] in {"opening_range","orb_break_up","orb_break_down","range_sweep_high","range_sweep_low","ambiguous_double_sweep","crt_double_sweep","crt_sweep_high","crt_sweep_low"}:
                result["timeframes"]["M15"]["market_structure_labels"].append(dict(code=e["kind"].upper(),
                    description="Closed-bar session/range overlay proxy; not a complete AMD or Turtle Soup strategy",
                    low=e["low"],high=e["high"],available_at=e["available_at"],timeframe="M15",
                    aliases=e["aliases"],kind="mechanical_proxy",execution_authorized=False))
    directions={c.direction for c in candidates}
    result["m15_trigger_ids"]=[c.setup_id for c in candidates]
    result["m15_trigger_directions"]=sorted(directions)
    frames=[result["timeframes"][tf] for tf in ("D1","H4","H1")]
    if any(f.get("status")!="shadow" for f in frames) or result["timeframes"]["M15"].get("status")!="shadow":return result
    trends={f.get("trend",0) for f in frames}
    if any(f.get("conflicting_shift") for f in frames) or len(trends- {0})>1 or len(directions)>1:
        return dict(result,reason="timeframe_conflict")
    if len(trends)!=1 or 0 in trends:return result
    d=next(iter(trends)); direction="bullish" if d==1 else "bearish"
    result["direction"]=direction
    m=result["timeframes"]["M15"]
    if m.get("conflicting_shift") or m.get("trend")==-d or (directions and directions!={direction}):
        return dict(result,reason="m15_conflict")
    if directions!={direction}:return dict(result,reason="no_matching_m15_trigger")
    return dict(result,status="shadow_aligned",reason="d1_h4_h1_m15_aligned")


def safe_top_down_context(bars, *, as_of, higher_timeframes=None):
    try:
        return top_down_context(bars,as_of=as_of,higher_timeframes=higher_timeframes)
    except (ValueError,TypeError,AttributeError,OverflowError):
        return {"status":"abstain","reason":"invalid_top_down_inputs","direction":None,
                "timeframes":{},"execution_authorized":False}
