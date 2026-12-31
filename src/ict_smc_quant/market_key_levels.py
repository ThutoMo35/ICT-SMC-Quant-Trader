"""Advisory price-level aggregation from existing structure/zone sources.

No scanner, signal, probability, sizing or execution logic is added.
"""
from datetime import datetime,timedelta
from math import isfinite
from .data_pipeline import timeframe_seconds,completed_at

FRAMES=("D1","H4","H1","M30","M15")
KINDS={"swing_high","swing_low","rolling_high","rolling_low","closed_candle_high",
       "closed_candle_low","equilibrium","fvg_low","fvg_high","order_block_low",
       "order_block_high","session_opening_high","session_opening_low"}


def structure_sources(prior,last,highs,lows,zones,pd,*,pivot,timeframe):
    """Build source receipts from the canonical confirmed swing detector."""
    result=[]
    def add(kind,role,price,origin,known):
        result.append(dict(timeframe=timeframe,kind=kind,role=role,price=price,
                           origin_utc=origin.isoformat(),available_at=known.isoformat()))
    for points,kind,role in ((highs,"swing_high","resistance"),(lows,"swing_low","support")):
        for i,price in points[-10:]:
            known=max(b.received_at for b in prior[i-pivot:i+pivot+1])
            add(kind,role,price,prior[i].timestamp,known)
    known=max(b.received_at for b in prior)
    hi=max(prior,key=lambda b:b.high);lo=min(prior,key=lambda b:b.low)
    add("rolling_high","resistance",hi.high,hi.timestamp,known)
    add("rolling_low","support",lo.low,lo.timestamp,known)
    add("closed_candle_high","resistance",last.high,last.timestamp,last.received_at)
    add("closed_candle_low","support",last.low,last.timestamp,last.received_at)
    if pd.get("status")=="mapped":
        add("equilibrium","neutral",pd["equilibrium"],last.timestamp,max(known,last.received_at))
    for z in zones[-12:]:
        role="support" if z["direction"]=="bullish" else "resistance"
        origin=datetime.fromisoformat(z["origin"]);known=datetime.fromisoformat(z["updated_at"])
        add(z["kind"]+"_low",role,z["remaining_low"],origin,known)
        add(z["kind"]+"_high",role,z["remaining_high"],origin,known)
    return result


def _utc(s):
    t=datetime.fromisoformat(s)
    if t.utcoffset()!=timedelta(0):raise ValueError("key level time must be UTC")
    return t


def _reaction(bar,low,high):
    # Closed OHLC cannot determine the order of two intrabar excursions.
    if bar.low>high or bar.high<low:return None
    if low<=bar.open<=high and bar.low<low and bar.high>high:
        return "two_sided_test"
    if bar.open<low and bar.close<low:
        return "sweep_above" if bar.high>high else "rejection_from_below"
    if bar.open>high and bar.close>high:
        return "sweep_below" if bar.low<low else "rejection_from_above"
    if bar.open<=high<bar.close:return "close_break_above"
    if bar.open>=low>bar.close:return "close_break_below"
    return "touch"


def unavailable(*,instrument,venue,as_of,included,excluded,reason):
    return dict(status="unavailable",reason=reason,instrument=instrument,venue=venue,
                as_of=as_of.isoformat(),included_timeframes=list(included),
                excluded_timeframes=dict(excluded),levels=[],nearest_above=None,nearest_below=None,
                execution_authorized=False,rule_version="market-key-levels-v1")


def analyze_levels(sources,bars,*,as_of,atr,instrument,venue,included,excluded):
    """Group nearby source prices without transitive chaining.

    Width is fixed at review time to 0.1 of the known M15 ATR; reactions
    are descriptive on the retrospective band, only after all contributors
    were available before a candle opened. No historical signal backdating,
    intrabar ordering, executable quote or statistically validated strength.
    """
    unavailable_args=dict(instrument=instrument,venue=venue,as_of=as_of,
                          included=included,excluded=excluded)
    b=list(bars)
    if as_of.utcoffset()!=timedelta(0):raise ValueError("UTC decision required")
    if len(b)>41:raise ValueError("bounded M15 level observation required")
    if any((x.instrument,x.venue)!=(instrument,venue) or timeframe_seconds(x.timeframe)!=900
           or not x.is_closed or completed_at(x)>as_of or not completed_at(x)<=x.received_at<=as_of
           or not 0<x.low<=min(x.open,x.close)<=max(x.open,x.close)<=x.high
           for x in b) or any(y.timestamp-x.timestamp!=timedelta(minutes=15) for x,y in zip(b,b[1:])):
        raise ValueError("invalid or discontinuous level observation")
    if not b or completed_at(b[-1])+timedelta(minutes=15)<=as_of:
        return unavailable(**unavailable_args,reason="missing_or_stale_m15")
    if not isfinite(atr) or atr<=0:
        return unavailable(**unavailable_args,reason="unavailable_positive_m15_atr")
    width=.1*atr
    ref=b[-1].close
    seen={}
    for s in sources:
        if (s["timeframe"] not in included or s["timeframe"] not in FRAMES or
                s["kind"] not in KINDS or s["role"] not in {"support","resistance","neutral"}
                or type(s["price"]) not in (int,float) or not isfinite(s["price"]) or s["price"]<=0
                or not _utc(s["origin_utc"])<=_utc(s["available_at"])<=as_of):
            raise ValueError("invalid key level source")
        key=tuple(s[k] for k in ("timeframe","kind","role","price","origin_utc","available_at"))+(s.get("session_name"),)
        seen[key]=s
    if not seen:return unavailable(**unavailable_args,reason="no_confirmed_sources")
    # The bounded source producers contribute at most 5*(20 pivots + 24
    # zone edges + 5 range/candle/EQ points) plus eight session points.
    if len(seen)>256:raise ValueError("too many level sources")
    groups=[]
    for s in sorted(seen.values(),key=lambda x:(x["price"],FRAMES.index(x["timeframe"]),x["kind"],x["origin_utc"],x["available_at"])):
        if not groups or s["price"]-groups[-1][0]["price"]>width:
            groups.append([s])
        else:groups[-1].append(s)
    rows=[]
    for group in groups:
        low=group[0]["price"];high=group[-1]["price"]
        known=max(_utc(s["available_at"]) for s in group)
        later=[x for x in b if x.timestamp>=known]
        counts={};last_event=None;last_reaction_at=None
        for bar in later:
            event=_reaction(bar,low,high)
            if event:
                counts[event]=counts.get(event,0)+1;last_event=event
                last_reaction_at=bar.timestamp.isoformat()
        location="below" if high<ref else "above" if low>ref else "at_price"
        distance=low-ref if location=="above" else ref-high if location=="below" else 0.
        d_atr=distance/atr;d_bps=distance/ref*10000
        if not isfinite(d_atr) or not isfinite(d_bps):raise ValueError("unrepresentable level distance")
        tfs=[tf for tf in FRAMES if any(s["timeframe"]==tf for s in group)]
        origins={(s["timeframe"],s["origin_utc"]) for s in group}
        rows.append(dict(low=low,high=high,location=location,distance_atr=d_atr,
                         distance_bps=d_bps,timeframes=tfs,source_kinds=sorted({s["kind"] for s in group}),
                         structural_roles=sorted({s["role"] for s in group}),source_count=len(group),
                         distinct_origin_count=len(origins),contributors=group,
                         latest_source_available_at=known.isoformat(),
                         eligible_bars=len(later),touch_bars=sum(counts.values()),
                         reaction_counts=counts,last_reaction=last_event,last_reaction_bar_utc=last_reaction_at,
                         execution_authorized=False))
    # Heuristic rank, not a probability or independent voting count. Aliases
    # from one source candle do not increase distinct origin or TF counts.
    rows.sort(key=lambda x:(-len(x["timeframes"]),-x["distinct_origin_count"],-x["touch_bars"],
                            x["distance_atr"],x["low"],x["high"]))
    for i,x in enumerate(rows,1):x["rank"]=i
    above=min((x for x in rows if x["location"]=="above"),key=lambda x:x["distance_atr"],default=None)
    below=min((x for x in rows if x["location"]=="below"),key=lambda x:x["distance_atr"],default=None)
    def nearest(x):
        return None if x is None else {k:x[k] for k in ("rank","low","high","distance_atr","distance_bps","timeframes")}
    result=unavailable(**unavailable_args,reason="retrospective_closed_bar_analytics")
    result.update(status="observed",reference_price=ref,m15_atr=atr,cluster_max_width=width,
                  available_at=max(max(x.received_at for x in b),max(_utc(s["available_at"]) for s in seen.values())).isoformat(),
                  reaction_window_start_utc=b[0].timestamp.isoformat(),
                  level_count=len(rows),reported_count=min(32,len(rows)),levels=rows[:32],
                  nearest_above=nearest(above),nearest_below=nearest(below),
                  rank_basis="distinct_timeframes_then_origins_then_touches_then_distance",
                  retrospective_band_only=True,independent_confirmation_verified=False)
    return result
