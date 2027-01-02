"""Cost-aware research-only standalone and combined strategy/day tests."""
from bisect import bisect_left,bisect_right
from collections import defaultdict
from math import isfinite,log1p
from statistics import mean
from datetime import timedelta
from zoneinfo import ZoneInfo

from .session_matrix import STEP,STRATEGIES,_signals,_segments
from .temporal import session_profile
from .cross_strategy_inference import COMBINATIONS,combine_signal_map
from .protected_horizon import protect,metrics,weekly_lower,COSTS

ALL_RULES=STRATEGIES+COMBINATIONS
CAT=ZoneInfo("Africa/Gaborone")


def _scope(p):
    return p["cat_weekday"],p["session"],tuple(p["killzones"])


def rule_map(bars,crypto):
    profiles=[session_profile(b.received_at,crypto=crypto) for b in bars]
    by=_signals(bars)
    by.update(combine_signal_map(by,[b.timestamp for b in bars],[_scope(p) for p in profiles]))
    return by,profiles


def shadow_strategy_decision(bars, *, as_of, rule, side, crypto=False):
    """Individual or combined evidence inspection; no route or sizing authority."""
    result=dict(status="abstain",reason="unqualified_strategy",rule=rule,
                direction=None,execution_authorized=False)
    try:
        if rule not in ALL_RULES or side not in ("buy","sell") or as_of.utcoffset()!=timedelta(0):
            return result
        source=list(bars)
        if any(b.timeframe.lower() not in ("15m","m15") for b in source) or len({(b.instrument,b.venue) for b in source})!=1:
            return result
        b=[x for x in source if x.is_closed and x.timestamp+STEP<=as_of and x.timestamp+STEP<=x.received_at<=as_of]
        if len(b)<41 or as_of>=b[-1].timestamp+2*STEP or any(y.timestamp-x.timestamp!=STEP for x,y in zip(b,b[1:])):
            return result
        by,p=rule_map(b,crypto)
        result.update(weekday=p[-1]["cat_weekday"],session=p[-1]["session"],
                      evidence_mode="combined" if rule in COMBINATIONS else "standalone")
        if p[-1]["session"]=="fx_closed":
            return result
        ds=by.get(rule,{}).get(b[-1].timestamp,set())
        if ds!={1 if side=="buy" else -1}:
            return result
        return dict(result,status="shadow_signal",reason="matching_closed_rule",direction=side)
    except (ValueError,TypeError,AttributeError,OverflowError,KeyError):
        return result


def evaluate_period(bars,funding,*,start,end,crypto=True,selected=None):
    """One standalone rule or guarded family combination per simulated path."""
    if (not bars or not funding or len({(b.instrument,b.venue,b.timeframe) for b in bars})!=1
        or any(not b.is_closed or b.timeframe.lower() not in ("15m","m15") or b.received_at<b.timestamp+STEP
               or b.timestamp<start or b.timestamp+STEP>end or min(b.open,b.high,b.low,b.close)<=0 for b in bars)
        or any(y.timestamp<=x.timestamp for x,y in zip(bars,bars[1:]))):
        raise ValueError("invalid canonical series")
    if any(not isfinite(rate) for _,rate in funding) or any(t2<=t for (t,_),(t2,_) in zip(funding,funding[1:])):
        raise ValueError("invalid funding")
    ft=[x[0] for x in funding]; fr=[abs(x[1]) for x in funding]
    keys=[(rule,day) for rule in ALL_RULES for day in range(7)] if selected is None else [(selected["rule"],selected["weekday"])]
    out={k:[] for k in keys}
    # ALL is an independently simulated unrestricted weekday reference.
    if selected is None:
        out.update({(rule,"ALL"):[] for rule in ALL_RULES})
    for b in _segments(bars):
        if len(b)<45:continue
        by,p=rule_map(b,crypto)
        opens=[session_profile(x.timestamp,crypto=crypto) for x in b]
        tr=[max(x.high-x.low,abs(x.high-b[i-1].close),abs(x.low-b[i-1].close)) if i else x.high-x.low for i,x in enumerate(b)]
        for rule,day in out:
            next_i=40
            signals=by.get(rule,{})
            for i in range(40,len(b)-5):
                if i<next_i:continue
                ds=signals.get(b[i].timestamp,set())
                if len(ds)!=1:continue
                j=i+2; d=next(iter(ds)); ep=opens[j]
                if ((day!="ALL" and ep["cat_weekday"]!=day) or ep["session"]=="fx_closed"
                    or _scope(ep)!=_scope(p[i]) or b[i].received_at>=b[j].timestamp):
                    continue
                if rule.startswith("orb_") and rule[4:] not in ep["active_sessions"]:
                    continue
                risk=1.5*mean(tr[i-13:i+1]); entry=b[j].open
                if risk<=0 or entry-2*risk<=0:continue
                price,at,reason,ambiguous=protect(b[j:j+4],d,entry,risk,step=STEP)
                fc=sum(fr[bisect_left(ft,b[j].timestamp):bisect_right(ft,at+timedelta(microseconds=1))])
                exposure=min(1.,.005/(risk/entry)); gross=d*(price-entry)/entry
                r=dict(at=at,entry_date=b[j].timestamp.astimezone(CAT).date().isoformat(),reason=reason,ambiguous=ambiguous,
                       log_account_proxy={str(c):log1p(exposure*(gross-c/10000-fc)) for c in COSTS})
                out[(rule,day)].append(r)
                next_i=int((at-b[0].timestamp)//STEP)+1
    return out


def day_metrics(records,start,end):
    shared=metrics(records,start,end)
    by_day=defaultdict(list)
    for r in records:by_day[r["entry_date"]].append(r["log_account_proxy"]["20"])
    shared["20"]["active_entry_days"]=len(by_day)
    shared["20"]["positive_active_entry_days"]=sum(sum(v)>0 for v in by_day.values())/len(by_day) if by_day else None
    return shared


def qualifies(m):
    return (m["trades"]>=40 and m["active_entry_days"]>=15
        and m["mean_log_account_proxy"] is not None and m["mean_log_account_proxy"]>0
        and m["profit_factor"] is not None and m["profit_factor"]>=1.2
        and m["positive_active_entry_days"] is not None and m["positive_active_entry_days"]>=.55
        and m["sharpe_ratio"] is not None and m["sharpe_ratio"]>=.5
        and m["max_closed_trade_drawdown"]<=.08)


def select_weekday(cells):
    good=[c for c in cells if c["weekday"]!="ALL" and qualifies(c["metrics"]["20"])]
    return min(good,key=lambda c:(-c["metrics"]["20"]["mean_log_account_proxy"],c["rule"],c["weekday"]),default=None)


def day_status(m):
    if m["trades"]<40 or m["active_entry_days"]<15:
        return "insufficient_evidence"
    if qualifies(m):
        return "development_candidate_unpromoted"
    return "negative_edge" if m["mean_log_account_proxy"] is not None and m["mean_log_account_proxy"]<=0 else "unqualified"


def weekday_affinity(discovery,evaluation,*,instrument,venue,rule,at):
    """Fail-closed shadow receipt review; never treat weekday as universally good."""
    import json
    from hashlib import sha256
    from datetime import datetime
    result=dict(status="abstain",reason="weekday_not_validated",rule=rule,
                execution_authorized=False)
    try:
        if at.utcoffset()!=timedelta(0) or rule not in ALL_RULES or venue!="BINANCE_FUTURES_USDM":
            return result
        weekday=at.astimezone(CAT).weekday()
        result["weekday"]=weekday
        if not isinstance(discovery,dict) or not isinstance(evaluation,dict):
            return result
        if (discovery.get("protocol")!="weekday-strategy-v1" or discovery.get("stage")!="development"
            or evaluation.get("protocol")!="weekday-strategy-v1" or evaluation.get("stage")!="holdout"
            or discovery.get("venue")!=venue or evaluation.get("venue")!=venue
            or discovery.get("promotion_allowed") is not False or evaluation.get("promotion_allowed") is not False):
            return result
        if not datetime.fromisoformat(discovery["period"][1])<=datetime.fromisoformat(evaluation["period"][0])<datetime.fromisoformat(evaluation["period"][1])<at:
            return result
        digest=sha256((json.dumps(discovery,allow_nan=False,separators=(",",":"))+"\n").encode()).hexdigest()
        if digest!=evaluation["discovery_sha256"]:
            return result
        rows=[x for x in discovery["results"] if x["symbol"]==instrument]
        eval_rows=[x for x in evaluation["results"] if x["symbol"]==instrument]
        if len(rows)!=1 or len(eval_rows)!=1:
            return result
        picked=select_weekday(rows[0]["cells"])
        if picked is None:
            return result
        identity={"rule":rule,"weekday":weekday}
        if {k:picked[k] for k in identity}!=identity or rows[0]["selected"]!=identity:
            return result
        e=eval_rows[0]
        if (e.get("selected")==identity and e.get("holdout_accessed") is True
            and e.get("holdout_pass") is True and qualifies(e["metrics"]["20"])
            and e["weekly_block_lower_mean_log_return"]>0):
            return dict(result,status="shadow_qualified",reason="matched_historical_weekday_receipts")
    except (ValueError,TypeError,KeyError,AttributeError,OverflowError):
        pass
    return result
