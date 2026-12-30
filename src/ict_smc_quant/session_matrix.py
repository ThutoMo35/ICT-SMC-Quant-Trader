"""Historical strategy × instrument × actual session/killzone diagnostics only."""
from collections import defaultdict
from datetime import datetime,timedelta,timezone
from math import log,isfinite
from statistics import mean
from .scanner import scan_bars
from .crt_orb import CRTConfig,ORBConfig,scan_crt,scan_orb
from .entry_context import entry_context
from .temporal import session_profile, SESSION_OPENINGS
from .risk_advanced import closed_replay_metrics

STEP=timedelta(minutes=15)
STRATEGIES=("erl_sweep_reversal","irl_sweep_reversal","fvg_continuation","bos_continuation",
            "cisd_displacement_proxy","crt","orb_sydney","orb_tokyo","orb_london","orb_new_york",
            "validated_fvg","validated_order_block","keltner_breakout","keltner_reversion","pretzel_mini_pup_proxy")
ORBS=SESSION_OPENINGS

def channel_signals(bars):
    """EMA20/Wilder ATR20 x2 channel; 15,3 stochastic recross proxy. Closed bars only."""
    b=list(bars);out=[];ks=[];ds=[];ema=None;atr=None;rs=[];prev=None
    for i,x in enumerate(b):
        tr=max(x.high-x.low,abs(x.high-b[i-1].close),abs(x.low-b[i-1].close)) if i else x.high-x.low
        rs.append(tr)
        if i<19:
            ks.append(None);ds.append(None);continue
        if ema is None:ema=mean(y.close for y in b[i-19:i+1]);atr=mean(rs[-20:])
        else:ema+=2/21*(x.close-ema);atr=(19*atr+tr)/20
        hi=max(y.high for y in b[i-14:i+1]);lo=min(y.low for y in b[i-14:i+1])
        k=(x.close-lo)/(hi-lo)*100 if hi>lo else 50.
        ks.append(k);d=mean(ks[-3:]) if len(ks)>=3 and all(z is not None for z in ks[-3:]) else None;ds.append(d)
        upper=ema+2*atr;lower=ema-2*atr
        row={"timestamp":x.timestamp,"mid":ema,"upper":upper,"lower":lower,"atr":atr,"stoch_k":k,"stoch_d":d,"directions":{}}
        if prev and atr>0:
            pr=b[i-1];prev_ema,pu,pl=prev
            if pr.close<=pu and x.close>upper and ema>prev_ema:row["directions"]["keltner_breakout"]=1
            elif pr.close>=pl and x.close<lower and ema<prev_ema:row["directions"]["keltner_breakout"]=-1
            flat=abs(ema-prev_ema)<=.1*atr
            if flat and x.low<lower<x.close<=ema:row["directions"]["keltner_reversion"]=1
            elif flat and x.high>upper>x.close>=ema:row["directions"]["keltner_reversion"]=-1
            if i>=24 and d is not None and ds[i-1] is not None and ds[i-2] is not None:
                # A cross against the trend followed by a recross and counter-candle break.
                up=ks[i-2]>=ds[i-2] and ks[i-1]<ds[i-1] and k>d
                down=ks[i-2]<=ds[i-2] and ks[i-1]>ds[i-1] and k<d
                if up and ema>prev_ema and x.close>max(pr.open,pr.close) and x.close>ema:row["directions"]["pretzel_mini_pup_proxy"]=1
                elif down and ema<prev_ema and x.close<min(pr.open,pr.close) and x.close<ema:row["directions"]["pretzel_mini_pup_proxy"]=-1
        prev=(ema,upper,lower);out.append(row)
    return out

def _segments(bars):
    out=[]
    for b in bars:
        if not out or b.timestamp-out[-1][-1].timestamp!=STEP:out.append([])
        out[-1].append(b)
    return out

def _signals(segment):
    by=defaultdict(lambda:defaultdict(set))
    def put(c,kind):
        by[kind][c.detected_at].add(1 if c.direction=="bullish" else -1)
    for c in scan_bars(segment):put(c,c.setup_type)
    for c in scan_crt(segment,CRTConfig(reference_bars=1,max_age_bars=1)):put(c,"crt")
    for name,zone,clock in ORBS:
        for c in scan_orb(segment,ORBConfig(timezone=zone,session_start=clock,opening_range_bars=2,max_session_minutes=180)):
            put(c,"orb_"+name)
    for z in entry_context(segment,as_of=segment[-1].received_at):
        # Formation event only, not the eventual lifecycle state or a future retest.
        by["validated_"+z["kind"]][datetime.fromisoformat(z["confirmed_at"])].add(1 if z["direction"]=="bullish" else -1)
    for r in channel_signals(segment):
        for kind,d in r["directions"].items():by[kind][r["timestamp"]].add(d)
    return by

def _metric(rows,start,end,cost):
    outcomes=[(t,g-cost/10000) for t,g,_ in rows]
    m=closed_replay_metrics(outcomes,start.date(),(end-timedelta(seconds=1)).date())
    days=defaultdict(list)
    for t,g,p in rows:days[t.date()].append(g-cost/10000)
    daily=[mean(v) for v in days.values()]
    return dict(n=m["trades"],days=len(daily),mean_bps=m["mean_net_trade_return"]*10000 if outcomes else None,
        win_rate=m["win_rate"],profit_factor=m["profit_factor"],drawdown=m["max_closed_trade_drawdown"],
        daily_positive=sum(r>0 for r in daily)/len(daily) if daily else None,
        compounded_return=m["compounded_return"],sharpe_ratio=m["sharpe_ratio"],
        sortino_ratio=m["sortino_ratio"],calmar_ratio=m["calmar_ratio"],
        raw_kelly_fraction=m["raw_kelly_fraction"],quarter_kelly_diagnostic=m["quarter_kelly_diagnostic"],
        conservative_quarter_kelly_diagnostic=m["conservative_quarter_kelly_diagnostic"],
        kelly_week_blocks=m["kelly_week_blocks"],kelly_uncertainty_status=m["kelly_uncertainty_status"],
        weekly_block_net_expectancy_lower=m["weekly_block_net_expectancy_lower"],
        weekly_block_raw_kelly_lower=m["weekly_block_raw_kelly_lower"],
        kelly_uncertainty_method=m["kelly_uncertainty_method"],
        ratio_status=m["ratio_status"],execution_authorized=False)

def evaluate_session_matrix(bars, *, start, split, end, crypto=False):
    """Frozen Oct/Nov research split supplied by caller, two-bar latency, four-bar hold.
    Entry stays in the decision session/killzone; exit stays in the same session. Non-overlap
    enforced independently per strategy; no portfolio/account return claim.
    """
    b=list(bars)
    if not b or not start<split<end or any(t.utcoffset()!=timedelta(0) for t in (start,split,end)):raise ValueError("invalid matrix scope")
    if len({(x.instrument,x.venue,x.timeframe) for x in b})!=1 or any(not x.is_closed or x.timeframe.lower() not in ("15m","m15") or x.received_at<x.timestamp+STEP or not all(isfinite(v) and v>0 for v in (x.open,x.high,x.low,x.close)) for x in b) or any(y.timestamp<=x.timestamp for x,y in zip(b,b[1:])):raise ValueError("invalid series")
    groups=defaultdict(lambda:{"train":[],"test":[]})
    conflicts=defaultdict(int);boundary=defaultdict(int)
    profiles={}
    def profile(t):
        if t not in profiles:profiles[t]=session_profile(t,crypto=crypto)
        return profiles[t]
    segments=_segments(b)
    for seg in segments:
        if len(seg)<25:continue
        by=_signals(seg)
        for kind,signals in by.items():
            next_i=20
            for i in range(20,len(seg)-5):
                ts=seg[i].timestamp
                if i<next_i or ts not in signals:continue
                ds=signals[ts]
                if len(ds)>1:conflicts[kind]+=1;continue
                entry=seg[i+2];exit=seg[i+5]
                if entry.timestamp<start or exit.timestamp+STEP>=end or seg[i].received_at>=entry.timestamp:continue
                if entry.timestamp<split<=exit.timestamp+STEP:continue
                fold="train" if entry.timestamp<split else "test"
                if fold=="train" and exit.timestamp+STEP>=split-timedelta(days=1):continue
                if fold=="test" and entry.timestamp<split+timedelta(days=1):continue
                p=profile(entry.timestamp);decision=profile(seg[i].received_at);last=profile(exit.timestamp)
                if p["session"]=="fx_closed" or (p["session"],p["killzones"])!=(decision["session"],decision["killzones"]) or p["session"]!=last["session"]:
                    boundary[kind]+=1;continue
                # ORBs only arise from their specified market open; don't count weekend pseudo-sessions.
                if kind.startswith("orb_") and kind[4:] not in p["active_sessions"]:continue
                d=next(iter(ds));g=d*log(exit.close/entry.open);row=(exit.timestamp+STEP-timedelta(microseconds=1),g,p)
                for key in ("ALL","session:"+p["session"],"session_kz:"+p["session"]+"|"+("+".join(p["killzones"]) or "none"),"cat_hour:"+str(p["cat_hour"]).zfill(2)):
                    groups[(kind,key)][fold].append(row)
                for kz in p["killzones"]:groups[(kind,"killzone:"+kz)][fold].append(row)
                next_i=i+6
    rows=[]
    for kind in STRATEGIES:
        groups.setdefault((kind,"ALL"),{"train":[],"test":[]})
    for (kind,key),f in sorted(groups.items()):
        a={str(c):_metric(f["train"],start,split,c) for c in (6,12)}
        z={str(c):_metric(f["test"],split,end,c) for c in (6,12)}
        train=a["12"];test=z["12"]
        train_ok=train["n"]>=30 and train["days"]>=10 and train["mean_bps"]>0 and train["daily_positive"]>=.6
        test_ok=test["n"]>=20 and test["days"]>=8 and test["mean_bps"]>0 and test["daily_positive"]>=.6
        rows.append(dict(strategy=kind,bucket=key,train=a,test=z,
            status="research_candidate_not_promoted" if train_ok and test_ok else "insufficient_sample" if min(train["n"],test["n"])<20 or min(train["days"],test["days"])<8 else "not_qualified",
            execution_authorized=False))
    # All predeclared unrestricted training paths, including zero-trade days.
    # Test/holdout outcomes are intentionally not used by this diagnostic.
    from math import expm1
    from .validation import selection_bias_report
    paths={}
    train_days=(split.date()-start.date()).days
    if train_days>=2:
        for kind in STRATEGIES:
            daily=defaultdict(float)
            for t,g,_ in groups[(kind,"ALL")]["train"]:
                daily[t.date()]+=g-12/10000
            paths[kind]=[expm1(daily[start.date()+timedelta(days=i)]) for i in range(train_days)]
        selection=selection_bias_report(paths)
    else:
        selection={"status":"unqualified","reason":"insufficient_observations","execution_authorized":False}
    selection.update(training_only=True,period=[start.isoformat(),split.isoformat()],cost_bps=12,funding_included=False,
                     equity_basis="closed-trade unit-notional proxy, not actual NAV")
    if "covariance_stress" in selection:
        selection["covariance_stress"].update(
            training_only=True, period=selection["period"], cost_bps=12,
            instrument=b[0].instrument, venue=b[0].venue, funding_included=False,
            market_coverage_verified=False)
    return dict(instrument=b[0].instrument,venue=b[0].venue,rows=len(b),segments=len(segments),first=b[0].timestamp.isoformat(),last=b[-1].timestamp.isoformat(),
                period=[start.isoformat(),split.isoformat(),end.isoformat()],cells=rows,conflicts=dict(conflicts),boundary_rejections=dict(boundary),selection_bias_diagnostic=selection,
                promotion_allowed=False,execution_authorized=False)


def affinity_review(matrix, *, instrument, venue, strategy, at, crypto=False):
    """Opt-in paper research gate; matrix cannot confer execution authority."""
    p=session_profile(at,crypto=crypto)
    key="session_kz:"+p["session"]+"|"+("+".join(p["killzones"]) or "none")
    result=dict(status="abstain",bucket=key,session_profile=p,reason="no_qualified_cell",execution_authorized=False)
    if not isinstance(matrix,dict):return result
    try:
        if (matrix["instrument"],matrix["venue"])!=(instrument,venue) or datetime.fromisoformat(matrix["period"][-1])>=at or matrix.get("promotion_allowed") is not False:
            return dict(result,reason="invalid_matrix_scope")
        cell=next((x for x in matrix["cells"] if x["strategy"]==strategy and x["bucket"]==key),None)
        if not cell:return result
        a,z=cell["train"]["12"],cell["test"]["12"]
        if (cell["status"]=="research_candidate_not_promoted" and a["n"]>=30 and a["days"]>=10
            and a["mean_bps"]>0 and a["daily_positive"]>=.6 and z["n"]>=20 and z["days"]>=8
            and z["mean_bps"]>0 and z["daily_positive"]>=.6):
            return dict(result,status="shadow_qualified",reason="historical_cell_passed_unpromoted",strategy=strategy)
    except (ValueError,TypeError,KeyError,AttributeError):return dict(result,reason="malformed_matrix")
    return result
