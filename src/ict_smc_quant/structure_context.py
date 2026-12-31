"""Closed-bar shadow structure context; liquidity levels are proxies, not observed stops."""
from math import isfinite
from datetime import datetime, timedelta
from .scanner import scan_bars
from .entry_context import entry_context, premium_discount_context
from .data_pipeline import timeframe_seconds, completed_at, aggregate_closed_utc
from .market_key_levels import structure_sources, analyze_levels, unavailable as unavailable_levels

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
            pivot_index,level=(highs[-1] if up else lows[-1])
            label("MSS","Displacement-confirmed structural shift proxy",direction=shift.split("_")[0],
                  level=level,pivot_at=a[pivot_index].timestamp.isoformat(),
                  event_open=last.timestamp.isoformat(),
                  pivot_available_at=max(x.received_at for x in a[pivot_index-pivot:pivot_index+pivot+1]).isoformat(),
                  reference_available_at=max(x.received_at for x in a).isoformat())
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
    # Reuse the confirmed swing pivots above. Unlike the rolling-range sweep,
    # these descriptors retain the reference candle and its causal window.
    reference_at=max(x.received_at for x in a).isoformat()
    for points,code,direction,extreme in ((highs,"BSL_SWING_RECLAIM","bearish",last.high),
                                          (lows,"SSL_SWING_RECLAIM","bullish",last.low)):
        if not points:continue
        i,level=points[-1]
        if (extreme>level>last.close if direction=="bearish" else extreme<level<last.close):
            label(code,"Confirmed swing extreme swept and close reclaimed; liquidity not directly observed",
                  direction=direction,level=level,extreme=extreme,pivot_at=a[i].timestamp.isoformat(),
                  event_open=last.timestamp.isoformat(),reference_available_at=reference_at,
                  pivot_available_at=max(x.received_at for x in a[i-pivot:i+pivot+1]).isoformat())
    pd=premium_discount_context(highs,lows,active,trend=trend,close=last.close)
    if hi>lo:
        # Keep one EQ descriptor: confirmed dealing range when available;
        # rolling-range fallback is explicitly non-actionable.
        mapped=pd.get("status")=="mapped"
        pl,ph=(pd["low"],pd["high"]) if mapped else (lo,hi)
        mid=(pl+ph)/2
        label("EQ","Confirmed dealing-range midpoint" if mapped else "Rolling range midpoint; no confirmed dealing range",level=mid)
        label("PREMIUM" if last.close>mid else "DISCOUNT" if last.close<mid else "EQ_PRICE",
              "Confirmed dealing-range half" if mapped else "Rolling range location only",low=pl,high=ph)
        if mapped and trend:
            label("OTE","Confirmed swing retracement proxy; not a trade signal",levels=pd["bullish_ote" if trend>0 else "bearish_ote"])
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
        range_position=(last.close-lo)/(hi-lo) if hi>lo else None,atr=atr,order_blocks=blocks,premium_discount=pd,
        key_level_sources=structure_sources(a,last,highs,lows,active,pd,pivot=pivot,timeframe=timeframe),
        market_structure_labels=labels,label_schema="ict-smc-descriptors-v1",
        scanner_evidence=[dict(id=c.setup_id,kind=c.setup_type,direction=c.direction) for c in candidates],
        execution_authorized=False)


CONTINUOUS_UTC_VENUES={"BINANCE_FUTURES_USDM"}

def top_down_context(m15, *, as_of, higher_timeframes=None, utc_continuous=None,
                     poi_quote=None,poi_max_spread=None,poi_extra_cost_bps=None):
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
    result=dict(rule_version="top-down-shadow-v2",as_of=as_of.isoformat(),instrument=key[0],venue=key[1],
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
                  available_at=latest.received_at.isoformat(), last_receipt_at=latest.received_at.isoformat(),
                  candle_high=latest.high, candle_low=latest.low,
                  candle_open=latest.open, candle_close=latest.close)
        if completed_at(latest)+step<=as_of:return dict(base,status="stale")
        # Require a contiguous trailing structure window, never bridge a gap.
        tail=eligible[-41:]
        if len(tail)<41:return dict(base,status="warmup")
        if any(b.timestamp-a.timestamp!=step for a,b in zip(tail,tail[1:])):return dict(base,status="discontinuous")
        x=structure(tail,as_of=as_of,timeframe=tf)
        # A structure observation depends on the whole trailing window,
        # not only the last candle by event time.
        base["available_at"]=x["available_at"]
        trend=x.get("trend",0)
        shift=x.get("structure_shift")
        conflicting_shift=bool(trend and shift and ((trend>0 and shift.startswith("bearish")) or (trend<0 and shift.startswith("bullish"))))
        return dict(base,status="shadow",trend=trend,structure_shift=shift,conflicting_shift=conflicting_shift,
                    external_high=x.get("external_high"), external_low=x.get("external_low"),
                    range_state=x.get("range_state"),range_position=x.get("range_position"),premium_discount=x.get("premium_discount"),
                    market_structure_labels=x.get("market_structure_labels",[]),atr=x.get("atr"),
                    key_level_sources=x.get("key_level_sources",[]))
    frame_data={}
    for tf in ("D1","H4","H1","M30"):
        if tf in supplied:
            values=list(supplied[tf]);source="native"
        elif utc_continuous:
            values=aggregate_closed_utc(bars,tf,as_of=as_of);source="strict_utc_aggregate"
        else:
            values=[];source="native_timeframe_required"
        frame_data[tf]=values
        result["timeframes"][tf]=observation(values,tf,source)
    result["timeframes"]["M15"]=observation(bars,"M15","native_closed_m15")
    frame_data["M15"]=bars
    # Advisory sequence uses canonical zone/pivot receipts without modifying
    # baseline alignment, M1 precision, session or independent risk gates.
    from .poi_sequence import POI_PAIRS,poi_entry_sequence
    frame_data["M5"]=supplied.get("M5",())
    result["poi_entry_sequences"]={f"{h}/{l}":poi_entry_sequence(frame_data[h],frame_data[l],
        as_of=as_of,higher_tf=h,lower_tf=l,quote=poi_quote,max_spread=poi_max_spread,
        extra_cost_bps=poi_extra_cost_bps) for h,l in POI_PAIRS}
    from .crt_orb import session_opening_context
    result["opening_ranges"]=session_opening_context(bars,as_of=as_of)
    # Reuse confirmed structure and session receipts; never rerun a second
    # detector or use stale/warmup higher-timeframe data for confirmation.
    included=[tf for tf,f in result["timeframes"].items() if f["status"]=="shadow"]
    excluded={tf:f["status"] for tf,f in result["timeframes"].items() if f["status"]!="shadow"}
    level_args=dict(as_of=as_of,instrument=key[0],venue=key[1],included=included,excluded=excluded)
    if "M15" not in included:
        result["market_key_levels"]=unavailable_levels(**level_args,reason="m15_not_qualified")
    else:
        sources=[v for tf in included for v in result["timeframes"][tf]["key_level_sources"]]
        for row in result["opening_ranges"]:
            if row.get("range_available_at") and row.get("high") is not None and row.get("low") is not None:
                for side,role in (("high","resistance"),("low","support")):
                    sources.append(dict(timeframe="M15",kind="session_opening_"+side,role=role,
                        price=row[side],origin_utc=row["open_utc"],available_at=row["range_available_at"],session_name=row["session"]))
        tail=[b for b in bars if b.is_closed and completed_at(b)<=as_of and b.received_at<=as_of][-41:]
        result["market_key_levels"]=analyze_levels(sources,tail,atr=result["timeframes"]["M15"]["atr"],**level_args)
    from .regime_shocks import classify
    observed=[x for x in result["opening_ranges"] if x["state"] in (
        "range_complete","inside_range","high_sweep_rejection","low_sweep_rejection","double_sweep",
        "accepted_above","accepted_below","breakout_above_unconfirmed","breakout_below_unconfirmed")]
    phase_by_state={"range_complete":"range_building","inside_range":"range_building",
                    "high_sweep_rejection":"liquidity_raid","low_sweep_rejection":"liquidity_raid",
                    "double_sweep":"ambiguous_raid","accepted_above":"directional_expansion",
                    "accepted_below":"directional_expansion","breakout_above_unconfirmed":"unconfirmed_expansion",
                    "breakout_below_unconfirmed":"unconfirmed_expansion"}
    regime_input=[b for b in bars if b.is_closed and completed_at(b)<=as_of and b.received_at<=as_of]
    result["market_cycle_context"]=dict(kind="intraday_range_raid_expansion_proxy",
        sessions=[dict(session=x["session"],phase=phase_by_state[x["state"]],bias=x["bias"]) for x in observed],
        regime=classify(regime_input,as_of=as_of) if regime_input else {"regime":"unavailable","entry_review_blocked":True},
        verified_wyckoff_phase=False,execution_authorized=False)
    result["daily_bias"]=dict(trend=result["timeframes"]["D1"].get("trend"),
         status=result["timeframes"]["D1"].get("status"),kind="closed_swing_bias_not_prediction")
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


def safe_top_down_context(bars, *, as_of, higher_timeframes=None,
                          poi_quote=None,poi_max_spread=None,poi_extra_cost_bps=None):
    try:
        return top_down_context(bars,as_of=as_of,higher_timeframes=higher_timeframes,
            poi_quote=poi_quote,poi_max_spread=poi_max_spread,poi_extra_cost_bps=poi_extra_cost_bps)
    except (ValueError,TypeError,AttributeError,OverflowError):
        return {"rule_version":"top-down-shadow-v2","status":"abstain","reason":"invalid_top_down_inputs","direction":None,
                "timeframes":{},"execution_authorized":False}


def precision_entry_context(m15, m1, *, as_of, higher_timeframes=None):
    """D1/H4/H1/M30/M15/M1 shadow precision path; no order authorization."""
    result={"skill_id":"ict_smc.precision_entry","rule_version":"precision-entry-shadow-v2",
            "status":"abstain","reason":"invalid_precision_context","execution_authorized":False}
    try:
        top=top_down_context(m15,as_of=as_of,higher_timeframes=higher_timeframes)
        result["top_down"]=top
        data=list(m1)
        key=(top["instrument"],top["venue"])
        if any((b.instrument,b.venue)!=key or timeframe_seconds(b.timeframe)!=60 for b in data):
            return result
        if any(a.timestamp>=b.timestamp for a,b in zip(data,data[1:])):
            return result
        eligible=[b for b in data if b.is_closed and completed_at(b)<=as_of and b.received_at<=as_of]
        if any(b.received_at<completed_at(b) or b.low<=0 for b in eligible):
            return result
        tail=eligible[-41:]
        if len(tail)<41:
            return dict(result,reason="m1_warmup_or_missing")
        if completed_at(tail[-1])+timedelta(minutes=1)<=as_of or any(b.timestamp-a.timestamp!=timedelta(minutes=1) for a,b in zip(tail,tail[1:])):
            return dict(result,reason="m1_stale_or_discontinuous")
        latest=tail[-1]; setups=[c for c in scan_bars(tail) if c.detected_at==latest.timestamp]
        dirs={c.direction for c in setups}
        result["m1"]=dict(high=latest.high,low=latest.low,open_utc=latest.timestamp.isoformat(),
                          available_at=max(b.received_at for b in tail).isoformat(),
                          trigger_ids=[c.setup_id for c in setups],trigger_directions=sorted(dirs))
        if top["status"]!="shadow_aligned":
            return dict(result,reason="higher_timeframe_bias_unqualified")
        d=1 if top["direction"]=="bullish" else -1
        m30=top["timeframes"]["M30"]
        if m30.get("status")!="shadow" or m30.get("trend")!=d or m30.get("conflicting_shift"):
            return dict(result,reason="m30_unqualified")
        # Opening-range acceptance or sweep rejection is a structural hypothesis,
        # not a calibrated forecast. Require at least one and no opposing bias.
        active_ranges=[r for r in top["opening_ranges"] if r["bias"]!="neutral"]
        if {r["bias"] for r in active_ranges}!={top["direction"]}:
            return dict(result,reason="opening_range_unqualified")
        def stamp(value):
            instant=datetime.fromisoformat(value)
            if instant.utcoffset()!=timedelta(0) or instant>as_of:
                raise ValueError("dependency receipt unavailable at decision")
            return instant
        m15_open=stamp(top["timeframes"]["M15"]["last_open"])
        if latest.timestamp<m15_open+timedelta(minutes=15):
            return dict(result,reason="m1_trigger_precedes_m15_confirmation")
        # All five higher/trigger timeframes AND the directional opening
        # observations must already be known at the start of the M1 trigger.
        # Merely receiving the M15 candle before the M1 *receipt* is too late.
        dependencies={}
        for tf in ("D1","H4","H1","M30","M15"):
            context=top["timeframes"][tf]
            if context.get("status")!="shadow":
                return dict(result,reason="context_dependency_unqualified")
            dependencies[tf]=stamp(context["available_at"])
        for row in active_ranges:
            name="opening:"+row["session"]
            if name in dependencies:raise ValueError("duplicate session dependency")
            dependencies[name]=stamp(row["bias_available_at"])
        context_at=max(dependencies.values())
        result["dependency_available_at"]={k:v.isoformat() for k,v in dependencies.items()}
        result["context_available_at"]=context_at.isoformat()
        if latest.timestamp<context_at:
            return dict(result,reason="m1_trigger_precedes_context_confirmation")
        if dirs!={top["direction"]}:
            return dict(result,reason="m1_trigger_unqualified")
        return dict(result,status="shadow_aligned",reason="all_frames_and_opening_bias_aligned",direction=top["direction"])
    except (ValueError,TypeError,AttributeError,OverflowError,KeyError):
        return result
