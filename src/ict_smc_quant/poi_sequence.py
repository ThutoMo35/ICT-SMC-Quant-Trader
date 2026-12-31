"""Chronological POI/sweep/MSS/FVG challenger receipt, advisory only.

Reuse canonical entry_context zones and structure swing labels. The sequence
does not place orders, infer a fill, or override any existing decision gate.
"""
from datetime import datetime,timedelta
from hashlib import sha256
from math import isfinite
from .data_pipeline import timeframe_seconds,completed_at
from .entry_context import entry_context

POI_PAIRS=(("D1","H1"),("H4","M15"),("H1","M5"))
# Fixed development specification, not empirically optimized.
FVG_RECENT_BARS=6
MAX_SWEEP_TO_MSS=6
LTF_CONTEXT_BARS=64
HTF_CONTEXT_BARS=113

def _stamp(value):
    x=datetime.fromisoformat(value)
    if x.utcoffset()!=timedelta(0):raise ValueError("UTC receipt required")
    return x

def _tail(data,tf,at,limit):
    """Latest contiguous suffix of closed receipts; never bridge a data gap."""
    step=timedelta(seconds=timeframe_seconds(tf))
    eligible=[b for b in data if b.is_closed and completed_at(b)<=at and b.received_at<=at]
    if not eligible or completed_at(eligible[-1])+step<=at:return []
    if any(b.received_at<completed_at(b) or b.low<=0 for b in eligible):
        raise ValueError("invalid price or premature receipt")
    result=[eligible[-1]]
    for b in reversed(eligible[:-1][-limit+1:]):
        if result[-1].timestamp-b.timestamp!=step:break
        result.append(b)
    return result[::-1]

def poi_entry_sequence(higher,lower,*,as_of,higher_tf,lower_tf,quote=None,
                       max_spread=None,extra_cost_bps=None):
    """One uniquely linked unfilled chronological observation or abstention.

    Pivot candle is the observed POI tap: already-known higher zone contains
    the confirmed lower swing. Later wick/reclaim, displacement-confirmed
    CHoCH/MSS, then the immediately following third FVG candle must each be
    known before its successor closes, with the sweep pivot already observed
    before the sweep opens. This allows ordinary close-plus-latency receipts
    without attributing a position before the third candle. Midpoint is a hypothetical future
    retracement level, not a simulated fill or a certified executable price.
    """
    result=dict(rule_version="poi-sweep-mss-fvg-shadow-v1",higher_tf=higher_tf,lower_tf=lower_tf,
                status="abstain",reason="missing_or_invalid_sequence_data",
                entry_filled=False,execution_authorized=False,
                protection_review=_unavailable_protection("sequence_not_qualified"))
    try:
        if as_of.utcoffset()!=timedelta(0) or (higher_tf,lower_tf) not in POI_PAIRS:return result
        h=list(higher);l=list(lower)
        if not h or not l:return result
        key=(l[0].instrument,l[0].venue)
        if any((x.instrument,x.venue)!=key or timeframe_seconds(x.timeframe)!=timeframe_seconds(tf)
               for data,tf in ((h,higher_tf),(l,lower_tf)) for x in data):return result
        if any(a.timestamp>=b.timestamp for data in (h,l) for a,b in zip(data,data[1:])):return result
        result.update(instrument=key[0],venue=key[1],as_of=as_of.isoformat())
        lt=_tail(l,lower_tf,as_of,LTF_CONTEXT_BARS)
        ht=_tail(h,higher_tf,as_of,HTF_CONTEXT_BARS)
        if len(lt)<43 or len(ht)<16:return dict(result,reason="stale_discontinuous_or_warmup")
        hm=timeframe_seconds(higher_tf)//60;lm=timeframe_seconds(lower_tf)//60
        def higher_zones(at):
            tail=_tail(h,higher_tf,at,HTF_CONTEXT_BARS)
            return entry_context(tail,minutes=hm,as_of=at) if len(tail)>=16 else []
        def active(z):return z["status"] in ("fresh","touched")
        gaps=[z for z in entry_context(lt,minutes=lm,as_of=as_of)
              if z["kind"]=="fvg" and active(z) and _stamp(z["confirmed_at"])>=lt[-FVG_RECENT_BARS].timestamp]
        if not gaps:return dict(result,reason="no_recent_active_fvg")
        live_ht={z["source"]:z for z in higher_zones(as_of) if active(z)}
        if not live_ht:return dict(result,reason="no_active_higher_poi")
        from .structure_context import structure
        by_open={x.timestamp:i for i,x in enumerate(lt)}
        labels_cache={}
        def labels(i):
            if i<40:return []
            if i not in labels_cache:
                tail=lt[i-40:i+1]
                if any(b.received_at>lt[i].received_at for b in tail):
                    labels_cache[i]=[]
                else:labels_cache[i]=structure(tail,as_of=lt[i].received_at,timeframe=lower_tf)["market_structure_labels"]
            return labels_cache[i]
        found=[];rejects=set()
        for gap in gaps:
            gi=by_open.get(_stamp(gap["confirmed_at"]),-1)
            mi=gi-1
            if mi<40 or gap["origin"]!=lt[gi-2].timestamp.isoformat():continue
            direction=gap["direction"];bull=direction=="bullish"
            mid=gap["low"]+(gap["high"]-gap["low"])/2
            if not (gap["remaining_low"]<mid<gap["remaining_high"]):
                rejects.add("midpoint_already_reached");continue
            if any(b.low<=mid if bull else b.high>=mid for b in lt[gi+1:]):
                rejects.add("midpoint_already_reached");continue
            if not (lt[-1].close>mid if bull else lt[-1].close<mid):
                rejects.add("midpoint_wrong_side");continue
            mss=[e for e in labels(mi) if e["code"]=="MSS" and e.get("direction")==direction
                 and _stamp(e["reference_available_at"])<=completed_at(lt[mi])
                 and _stamp(e["pivot_available_at"])<=completed_at(lt[mi])
                 and _stamp(e["available_at"])<=completed_at(lt[gi])]
            if len(mss)!=1:
                rejects.add("no_causal_displacement_mss");continue
            causal_sweep=False
            for si in range(max(40,mi-MAX_SWEEP_TO_MSS),mi):
                sweeps=[e for e in labels(si) if e["code"] in ("SSL_SWING_RECLAIM","BSL_SWING_RECLAIM")]
                if len(sweeps)!=1 or sweeps[0]["direction"]!=direction:continue
                sweep=sweeps[0]
                if (_stamp(sweep["pivot_available_at"])>lt[si].timestamp
                    or _stamp(sweep["reference_available_at"])>completed_at(lt[si])
                    or _stamp(sweep["available_at"])>completed_at(lt[mi])):continue
                causal_sweep=True
                pi=by_open.get(_stamp(sweep["pivot_at"]),-1)
                if not 0<=pi<si:continue
                # A later-known higher zone is not a POI at the pivot.
                prior=higher_zones(lt[pi].timestamp)
                at_sweep={z["source"] for z in higher_zones(lt[si].timestamp) if active(z)}
                matches=[]
                for z in prior:
                    if not active(z) or z["source"] not in live_ht or z["source"] not in at_sweep or z["direction"]!=direction:continue
                    if _stamp(z["available_at"])>lt[pi].timestamp:continue
                    if not z["remaining_low"]<=sweep["level"]<=z["remaining_high"]:continue
                    # Lower-timeframe bars can invalidate a POI while its
                    # enclosing higher candle has not closed yet.
                    if any(b.low<=z["low"] if bull else b.high>=z["high"] for b in lt[pi:]):continue
                    if any(b.low<sweep["extreme"] if bull else b.high>sweep["extreme"] for b in lt[si+1:]):continue
                    matches.append(z)
                # A confirming FVG and its linked OB are one lineage, not
                # two votes; prefer the FVG when both qualify.
                families={}
                for z in matches:
                    family=z.get("confirming_fvg",z["source"])
                    if family not in families or z["kind"]=="fvg":families[family]=z
                if len(families)!=1:
                    rejects.add("ambiguous_or_unqualified_higher_poi");continue
                z=next(iter(families.values()))
                sequence_id=sha256("|".join((*key,higher_tf,lower_tf,direction,z["source"],
                    sweep["pivot_at"],sweep["event_open"],mss[0]["event_open"],gap["source"])).encode()).hexdigest()
                found.append(dict(result,sequence_id=sequence_id,status="shadow_sequence",reason="linked_unfilled_midpoint_observation",
                    direction=direction,poi={**z,"tap_open":lt[pi].timestamp.isoformat(),"tap_available_at":lt[pi].received_at.isoformat()},
                    sweep=sweep,mss=mss[0],fvg=gap,entry_midpoint=mid,sweep_extreme=sweep["extreme"],
                    available_at=max(_stamp(gap["available_at"]),max(x.received_at for x in lt),max(x.received_at for x in ht)).isoformat()))
            if not causal_sweep:rejects.add("no_causal_swing_sweep")
        if len(found)==1:
            result=found[0]
            return dict(result,protection_review=_protection_review(result,quote,max_spread,extra_cost_bps))
        if len(found)>1:return dict(result,reason="ambiguous_sequences")
        return dict(result,reason="incomplete_causal_sequence",rejections=sorted(rejects))
    except (ValueError,TypeError,AttributeError,KeyError,IndexError,OverflowError):
        return result


def _unavailable_protection(reason):
    return dict(rule_version="poi-protection-shadow-v1",status="abstain",reason=reason,
                entry_filled=False,execution_authorized=False)

def _protection_review(sequence,quote,max_spread,extra_cost_bps):
    """Advisory geometry from a qualified sequence and a scoped quote receipt.

    The midpoint is a hypothetical executable-side limit, not a chart-price
    fill. The same side convention applies to the stop/target on liquidation.
    Thus spread is represented by the bid/ask sides, not charged again as
    extra friction. Explicit additional fee/slippage assumptions are in bps
    of the limit, not measured execution costs. No assertion about intervening
    quote coverage, position size, actual fill or execution authority.
    """
    from .spread_forecast import TimedSpreadQuote
    from .order_simulation import Quote,spread_exceeds
    from .protection_plan import plan
    fail=_unavailable_protection
    if quote is None:return fail("missing_quote")
    def valid(v):return type(v) in (int,float) and isfinite(v)
    try:
        if (not valid(max_spread) or max_spread<=0 or
            not valid(extra_cost_bps) or extra_cost_bps<0):
            return fail("missing_or_invalid_cost_policy")
        if type(quote) is not TimedSpreadQuote:return fail("invalid_quote_receipt")
        q=quote.quote
        if (q.instrument,quote.venue)!=(sequence["instrument"],sequence["venue"]):
            return fail("quote_scope_mismatch")
        decision=_stamp(sequence["as_of"])
        available=_stamp(sequence["available_at"])
        if not available<=q.timestamp<=quote.received_at<=decision:
            return fail("quote_not_causal")
        if decision-q.timestamp>timedelta(seconds=5):return fail("stale_quote")
        if spread_exceeds(Quote(q.timestamp,q.bid,q.ask),max_spread):
            return fail("spread_limit")
        entry=sequence["entry_midpoint"];extreme=sequence["sweep_extreme"]
        bull=sequence["direction"]=="bullish";d=1 if bull else -1
        # Reject even a straddling quote. A single snapshot cannot attest
        # whether an earlier hypothetical retracement was reached.
        if not (q.bid>entry if bull else q.ask<entry):
            return fail("midpoint_reached_or_wrong_side")
        cost=(entry/10000)*extra_cost_bps
        geometry=plan(entry,extreme,sequence["fvg"]["atr"],max_spread,
                      sequence["direction"],reward_r=2.,round_trip_cost=cost)
        risk=geometry["risk_distance"];target=geometry["target"]
        net2=entry+d*(2*risk+3*cost)
        net=geometry["net_reward_r"]
        if (not all(valid(v) for v in (cost,risk,target,net2,net)) or
            min(risk,target,net2)<=0 or net<=0 or
            not d*(extreme-geometry["stop"])>0 or
            not d*(target-entry)>0 or not d*(net2-entry)>0):
            return fail("invalid_or_unfavourable_protection")
        return dict(rule_version="poi-protection-shadow-v1",status="shadow_protection",
                    reason="hypothetical_quote_side_geometry",sequence_id=sequence["sequence_id"],
                    instrument=q.instrument,venue=quote.venue,direction=sequence["direction"],
                    as_of=sequence["as_of"],quote_event_at=q.timestamp.isoformat(),
                    quote_received_at=quote.received_at.isoformat(),
                    quote_receipt_basis=quote.receipt_basis,quote_source_id=q.source_id,
                    quote_file_sha256=q.source_file_sha256,quote_sequence=q.sequence,
                    bid=q.bid,ask=q.ask,spread=q.ask-q.bid,max_spread=max_spread,
                    entry_midpoint=entry,sweep_extreme=extreme,atr=sequence["fvg"]["atr"],
                    stop=geometry["stop"],target=target,risk_distance=risk,
                    gross_reward_r=geometry["reward_r"],net_reward_r=net,
                    net_2r_target=net2,extra_cost_bps=extra_cost_bps,
                    extra_round_trip_cost=cost,quote_path_verified=False,
                    entry_filled=False,execution_authorized=False)
    except (ValueError,TypeError,AttributeError,KeyError,OverflowError,ZeroDivisionError):
        return fail("invalid_or_unfavourable_protection")
