"""Historical replay utilities for deterministic scanner/forecast evaluation."""
from __future__ import annotations
from dataclasses import dataclass, replace
from datetime import datetime, timezone, timedelta
from collections import defaultdict
from pathlib import Path
import csv, math, hashlib, os, statistics
from typing import Iterable
from .contracts import ForecastRecord, MarketBar, SetupCandidate
from .forecast import forecast_baselines
from .scanner import ScannerConfig, scan_bars
from .historical_data import parse_binance_usdm_klines
from .risk_advanced import closed_replay_metrics
from .temporal import opening_session_active


@dataclass(frozen=True, slots=True)
class ReplayResult:
    forecasts: tuple[ForecastRecord, ...]
    setups: tuple[SetupCandidate, ...]
    evaluated_forecasts: int
    skipped_forecasts: int


def replay_history(bars: Iterable[MarketBar], *, lookback_bars: int = 50,
                   horizon_bars: int = 1,
                   scanner_config: ScannerConfig | None = None) -> ReplayResult:
    """Walk forward; future bars are used only to score already-issued forecasts."""
    data = list(bars)
    if any(not b.is_closed for b in data):
        raise ValueError("replay accepts closed bars only")
    if any(data[i].timestamp >= data[i + 1].timestamp for i in range(len(data) - 1)):
        raise ValueError("bars must be strictly chronological")
    if lookback_bars < 2 or horizon_bars < 1:
        raise ValueError("lookback_bars must be >= 2 and horizon_bars >= 1")
    if len(data) < lookback_bars + horizon_bars:
        return ReplayResult((), tuple(scan_bars(data, scanner_config)), 0, 0)
    forecasts: list[ForecastRecord] = []
    evaluated = skipped = 0
    for cutoff_index in range(lookback_bars - 1, len(data) - horizon_bars):
        history = data[:cutoff_index + 1]
        issue_time = history[-1].received_at
        current = history[-1].close
        future_bar = data[cutoff_index + horizon_bars]
        if current <= 0 or future_bar.received_at <= issue_time:
            skipped += 2
            continue
        actual = future_bar.close / current - 1.0
        for record in forecast_baselines(history, horizon_bars, issued_at=issue_time):
            forecasts.append(replace(record, actual_return=actual, evaluation_status="evaluated"))
            evaluated += 1
    setups = tuple(scan_bars(data, scanner_config))
    return ReplayResult(tuple(forecasts), setups, evaluated, skipped)


def evaluate(bars, candidates, start, end, cost, delay=1, *, outcome_sink=None):
    by_time=defaultdict(list)
    for c in candidates:
        by_time[c.detected_at].append(c)
    i=max(20,start)
    nav=peak=1.0
    dd=0.0
    returns=[]
    outcomes=[]
    conflicts=0
    while i+delay+3<end:
        options=by_time[bars[i].timestamp]
        if len({c.direction for c in options})>1:
            conflicts+=1
            i+=1
            continue
        if not options:
            i+=1
            continue
        c=sorted(options,key=lambda c:(-c.evidence_score,c.setup_type,c.direction))[0]
        entry=bars[i+delay].open
        exit_price=bars[i+delay+3].close
        direction=1 if c.direction=="bullish" else -1
        r=direction*math.log(exit_price/entry)-cost/10000
        returns.append(r)
        exit_at=bars[i+delay+3].timestamp+timedelta(minutes=15,microseconds=-1)
        outcomes.append((exit_at,r))
        nav*=math.exp(r)
        peak=max(peak,nav)
        dd=max(dd,1-nav/peak)
        i+=delay+4
    if outcome_sink is not None:
        outcome_sink.extend(outcomes)
    metrics=closed_replay_metrics(outcomes,bars[start].timestamp.date(),bars[end-1].timestamp.date()) if start<end else None
    return dict(risk_diagnostics=metrics,n=len(returns),conflicting_bars_skipped=conflicts,win_rate=sum(r>0 for r in returns)/len(returns) if returns else None,
                compounded_return=nav-1,max_closed_trade_drawdown=dd,
                mean_log_return=sum(returns)/len(returns) if returns else None)

def run_exact_scanner(rows,symbol,cutoff,original=False):
    batch=parse_binance_usdm_klines(rows,symbol=symbol,interval="15m",retrieved_at=cutoff,require_contiguous=True)
    bars=batch.bars
    candidates=scan_bars(bars,ScannerConfig())
    # Prefix invariance: compare actual scanner outputs at multiple cutoffs.
    for k in sorted(set([min(300,len(bars)),len(bars)//2,len(bars)])):
        if k<21: continue
        assert scan_bars(bars[:k])==[c for c in candidates if c.detected_at<=bars[k-1].timestamp]
    windows=[]
    if original:
        windows=[("development",20,300),("holdout",300,500)]
    else:
        # Fixed rules, expanding history; no fitting or threshold selection.
        # 30-day initial history, successive disjoint 14-day evaluation blocks.
        windows=[("fold_"+str(i),s,min(s+1344,len(bars))) for i,s in enumerate(range(2880,len(bars)-1343,1344),1)]
        if not windows: raise ValueError("insufficient history for complete folds")
    aggregate={str(c):[] for c in (0,6,12)}
    folds=[]
    for n,s,e in windows:
        costs={}
        for c in (0,6,12):
            costs[str(c)]=evaluate(bars,candidates,s,e,c,1 if original else 2,
                                   outcome_sink=aggregate[str(c)])
        folds.append(dict(name=n,start=bars[s].timestamp.isoformat(),end=bars[e-1].timestamp.isoformat(),costs=costs))
    totals=None if original else {k:closed_replay_metrics(v,bars[windows[0][1]].timestamp.date(),
                       bars[windows[-1][2]-1].timestamp.date()) for k,v in aggregate.items()}
    return dict(symbol=symbol,rows=len(bars),digest=batch.content_sha256,
        scanner_sha256=hashlib.sha256(__import__("inspect").getsource(__import__("ict_smc_quant.scanner",fromlist=["scan_bars"])).encode()).hexdigest(),
        first=bars[0].timestamp.isoformat(),last=bars[-1].timestamp.isoformat(),
        mode="original optimistic next-open comparison" if original else "conservative second-next-open fixed-rule rolling evaluation",
        folds=folds,aggregate_risk_metrics=totals,execution_authorized=False)


def _bundled_rows():
    """Fixed bundled public BTC fixture; no arbitrary path, no broker or execution."""
    source=os.environ.get("ICT_SMC_SOURCE_DIR")
    folder=(Path(source) / "tests" / "fixtures" / "walk_forward" if source else
            Path(__file__).resolve().parent / "resources" / "walk_forward")
    rows=[]
    for name in ("btc_2026-09-01.csv","btc_2026-10-01.csv","btc_2026-11-01.csv","btc_2026-12-01.csv"):
        path=folder/name
        if path.is_symlink() or path.stat().st_size>4*1024*1024:
            raise ValueError("unsafe bundled replay fixture")
        with path.open(newline="",encoding="utf-8") as f:
            rows.extend(list(csv.reader(f))[1:])
    return rows


def run_bundled_scanner_diagnostic():
    return run_exact_scanner(_bundled_rows(),"BTCUSDT",datetime(2026,12,26,0,0,2,tzinfo=timezone.utc))


def run_bundled_sniper_diagnostic():
    """Research-only predeclared sniper/structural challenger, never a live or paper order path.

    OHLC stop-first and conservative fill assumptions; no executable quotes, funding,
    queue priority or partial fills. Risk-sized proxy is not the actual risk governor.
    The protected scanner is unchanged.
    """
    bars=list(parse_binance_usdm_klines(_bundled_rows(),symbol='BTCUSDT',interval='15m',retrieved_at=datetime(2026,12,26,0,0,2,tzinfo=timezone.utc),require_contiguous=True).bars)
    cand=scan_bars(bars); by=defaultdict(list)
    for c in cand:by[c.detected_at].append(c)
    tr=[max(b.high-b.low,abs(b.high-bars[i-1].close),abs(b.low-bars[i-1].close)) if i else b.high-b.low for i,b in enumerate(bars)]
    def atr(i):return sum(tr[i-13:i+1])/14
    session=opening_session_active
    # predeclared alternatives; no parameter search. 2-bar latency, FVG/sweep zone midpoint, stop 0.1ATR beyond invalidation; 1.5R target; 8 bar maximum hold and limit expires after 3 eligible bars.
    variants=[('structural_market',None,False,False),('fvg_midpoint', 'fvg_continuation',True,False),('fvg_midpoint_sessions','fvg_continuation',True,True),('erl_midpoint_sessions','erl_sweep_reversal',True,True)]
    def sim(start,end,fam,limit,session_only,cost=6):
        trades=[];i=max(start,20);missed=0; reasons=defaultdict(int);cap=1.0
        while i+2+8<end:
            opts=[c for c in by[bars[i].timestamp] if fam is None or c.setup_type==fam]
            if len({c.direction for c in opts})!=1 or (session_only and not session(bars[i+2].timestamp)):i+=1;continue
            c=sorted(opts,key=lambda c:(-c.evidence_score,c.setup_type,c.direction))[0]
            d=1 if c.direction=='bullish' else -1; a=atr(i)
            entry=(c.entry_zone_low+c.entry_zone_high)/2 if limit and c.entry_zone_low is not None else (bars[i+2].open if not limit else None)
            if entry is None or a<=0:i+=1;continue
            stop=c.invalidation_level-d*.1*a; dist=d*(entry-stop)
            if not .25*a<=dist<=2*a:i+=1;reasons['stop_distance']+=1;continue
            target=entry+d*dist*1.5
            j=i+2
            if limit:
                fills=[k for k in range(j,min(j+3,end-8)) if (not session_only or session(bars[k].timestamp)) and (bars[k].low<=entry if d==1 else bars[k].high>=entry)]
                if not fills:missed+=1;i=j+3;continue
                j=fills[0]
            if j+7>=end:break
            # Unit-notional and conservative fixed initial equity proxy with max risk 0.5%, no leverage, cap after loss.
            # Stop gaps fill at worse opening price. Limit fill bar may stop, never target (unknown intrabar path).
            e=j+7;x=bars[e].close;why='time_exit'
            for k in range(j,j+8):
                b=bars[k]
                if d==1 and b.low<=stop or d==-1 and b.high>=stop:
                    x=min(stop,b.open) if d==1 else max(stop,b.open);e=k;why='stop';break
                if k>j and (d==1 and b.high>=target or d==-1 and b.low<=target):
                    x=target;e=k;why='target';break
                # for session-filtered candidates, close before leaving opening window; no overnight exposure
                if session_only and not session(b.timestamp+timedelta(minutes=15)):
                    x=b.close;e=k;why='session_close';break
            ret=d*(x-entry)/entry-cost/1e4; qty=min(cap,.005/(dist/entry+cost/1e4))
            r=ret*qty
            if r<0:cap=min(cap,qty)
            trades.append((ret,r,why));i=e+1
        v=[x[0] for x in trades];s=[x[1] for x in trades];w=[x for x in v if x>0];l=[-x for x in v if x<0]
        eq=1;pk=1;dd=0
        for x in s:eq+=x;pk=max(pk,eq);dd=max(dd,1-eq/pk)
        return dict(execution_authorized=False,n=len(v),win_rate=len(w)/len(v) if v else None,net_unit_return=math.prod(1+x for x in v)-1,net_bps=statistics.mean(v)*10000 if v else None,pf=sum(w)/sum(l) if l else None,fixed_initial_risk_pnl=sum(s),fixed_initial_risk_dd=dd,missed_limits=missed,exit_reasons=dict((k,sum(x[2]==k for x in trades)) for k in ('stop','target','session_close','time_exit')),rejections=dict(reasons))
    out={}
    ranges={'development':(2880,2880+4*1344),'later_evaluation':(2880+4*1344,2880+6*1344)}
    for phase,(start,end) in ranges.items():
        out[phase]={'proxy_baseline':{str(c):evaluate(bars,cand,start,end,c,2) for c in (0,6,12)}}
        for name,family,limit,sess in variants:
            out[phase][name]={str(c):sim(start,end,family,limit,sess,c) for c in (0,6,12)}
    return dict(rows=len(bars),research_only=True,execution_authorized=False,promotion_allowed=False,
                assumptions="Two-bar latency, zone midpoint limit 3-bar expiry, 0.1 ATR buffer, 0.25–2 ATR distance, 1.5R target, stop first, max 8 bars, optional weekday opening window close, no quote/funding model",result=out)


def guarded_expectancy_research(bars, *, cost_bps=6, seed=17):
    """Versioned, conservative conditional expectancy challenger; no promotion.

    Exact scanner, reject conflicting directions rather than alphabetical direction
    tie breaks. Fit only matured, non-overlapping training episodes with a 1-day
    embargo. A seven-day block lower-tail screening estimate accounts for some
    temporal dependence; it is not a calibrated probability or definitive CI.
    Never optimize bounds on evaluated folds. The default action is abstain.
    """
    from random import Random
    from math import log
    from statistics import mean
    from collections import defaultdict
    if cost_bps not in (6,12):
        raise ValueError("predeclared cost scenarios only")
    if len(bars)<4224:
        raise ValueError("insufficient historical bars")
    candidates=defaultdict(list)
    for c in scan_bars(bars):candidates[c.detected_at].append(c)
    samples=[];conflicts=0
    for i in range(20,len(bars)-5):
        options=candidates[bars[i].timestamp]
        if not options:continue
        if len({c.direction for c in options})!=1:
            conflicts+=1;continue
        c=min(options,key=lambda x:(-x.evidence_score,x.setup_type,x.direction))
        d=1 if c.direction=="bullish" else -1
        vol=mean(abs(log(bars[j].close/bars[j-1].close)) for j in range(i-13,i+1))
        key=(c.setup_type,d,int(vol>=.002),int(d*log(bars[i].close/bars[i-20].close)>0))
        net=d*log(bars[i+5].close/bars[i+2].open)-cost_bps/10000
        samples.append((i,key,net))
    folds=[];rng=Random(seed)
    all_outcomes=[]
    for start in range(2880,len(bars)-1343,1344):
        # Training episodes cannot overlap each other nor the embargo/start boundary.
        groups=defaultdict(list);next_train=0
        for i,key,r in samples:
            if i<next_train or i+5>=start-96:continue
            groups[key].append((bars[i+5].timestamp.date(),r));next_train=i+6
        estimates={}
        first=bars[0].timestamp.date();last=bars[start-97].timestamp.date()
        n_days=(last-first).days+1
        for key,values in sorted(groups.items()):
            daily=defaultdict(lambda:[0.,0])
            for stamp,r in values:daily[stamp][0]+=r;daily[stamp][1]+=1
            if len(values)<30 or len(daily)<15:continue
            pairs=[daily[first+timedelta(days=j)] for j in range(n_days)]
            means=[]
            for _ in range(300):
                total=count=0;j=0
                while j<n_days:
                    k=rng.randrange(n_days)
                    for x in range(min(7,n_days-j)):
                        a,n=pairs[(k+x)%n_days];total+=a;count+=n
                    j+=min(7,n_days-j)
                if count:means.append(total/(count+20))
            if len(means)<285:continue
            means.sort()
            lower=means[int(.05*len(means))]
            shrunk=sum(r for _,r in values)/(len(values)+20)
            if lower>0 and shrunk>0:estimates[key]=lower
        chosen=[];next_i=start;end=start+1344;abstained=0
        for i,key,r in samples:
            if i<next_i or i<start or i+5>=end:continue
            if key not in estimates:abstained+=1;continue
            chosen.append((bars[i+5].timestamp+timedelta(minutes=15,microseconds=-1),r));next_i=i+6
        all_outcomes.extend(chosen)
        metrics=closed_replay_metrics(chosen,bars[start].timestamp.date(),bars[end-1].timestamp.date())
        folds.append(dict(start=bars[start].timestamp.isoformat(),end=bars[end-1].timestamp.isoformat(),
                          trained_groups=len(groups),eligible_groups=len(estimates),abstained=abstained,
                          metrics=metrics))
    result=closed_replay_metrics(all_outcomes,bars[2880].timestamp.date(),datetime.fromisoformat(folds[-1]['end']).date())
    return dict(version="guarded-expectancy-v1",cost_bps=cost_bps,seed=seed,conflicting_signal_bars_rejected=conflicts,
                folds=folds,aggregate=result,execution_authorized=False,promotion_allowed=False,
                limitations="Previously inspected bars; group screening heuristic, not calibrated probability; no quote/funding model. No trade when lower bound nonpositive or evidence insufficient.")


def run_bundled_guarded_expectancy_diagnostic():
    bars=parse_binance_usdm_klines(_bundled_rows(),symbol="BTCUSDT",interval="15m",
        retrieved_at=datetime(2026,12,26,0,0,2,tzinfo=timezone.utc),require_contiguous=True).bars
    return {str(cost):guarded_expectancy_research(bars,cost_bps=cost) for cost in (6,12)}


def run_bundled_top_down_diagnostic():
    from .structure_context import safe_top_down_context
    bars=parse_binance_usdm_klines(_bundled_rows(),symbol="BTCUSDT",interval="15m",
        retrieved_at=datetime(2026,12,26,0,0,2,tzinfo=timezone.utc),require_contiguous=True).bars
    result=safe_top_down_context(bars,as_of=bars[-1].received_at)
    from .entry_context import entry_context
    from collections import Counter
    zones=entry_context(bars,as_of=bars[-1].received_at)
    result["validated_zones"]={
        "counts":{kind:dict(Counter(z["status"] for z in zones if z["kind"]==kind))
                  for kind in ("fvg","order_block")},
        "active":[z for z in zones if z["status"] in ("fresh","touched")],
        "execution_authorized":False
    }

    from .strategy_registry import catalogue_summary, catalogue_index
    return dict(result,strategy_catalogue=catalogue_summary(),catalogue_index=catalogue_index(),research_only=True,source="Bundled historical BTCUSDT M15; close-plus-delay receipt assumption",data_rows=len(bars))


def run_bundled_backprop_diagnostic():
    from .ml_catalogue import backprop_walk_forward
    from .hardware_profile import detect,budget
    bars=parse_binance_usdm_klines(_bundled_rows(),symbol="BTCUSDT",interval="15m",
        retrieved_at=datetime(2026,12,26,0,0,2,tzinfo=timezone.utc),require_contiguous=True).bars
    try:
        import sklearn
    except ImportError:
        return {"status":"ml_extra_not_installed","execution_authorized":False,"promotion_allowed":False}
    return backprop_walk_forward(bars,resources=budget(detect()))


def run_bundled_session_matrix():
    from .session_matrix import evaluate_session_matrix
    bars=parse_binance_usdm_klines(_bundled_rows(),symbol="BTCUSDT",interval="15m",
        retrieved_at=datetime(2026,12,26,0,0,2,tzinfo=timezone.utc),require_contiguous=True).bars
    start=datetime(2026,10,1,tzinfo=timezone.utc);split=datetime(2026,11,16,tzinfo=timezone.utc);end=datetime(2026,12,25,tzinfo=timezone.utc)
    return evaluate_session_matrix([b for b in bars if start<=b.timestamp<end],start=start,split=split,end=end,crypto=True)


def run_bundled_session_feature_ablation():
    from .ml_catalogue import session_feature_ablation
    from .hardware_profile import budget,detect
    try:import sklearn
    except ImportError:return {"status":"ml_extra_not_installed","execution_authorized":False}
    from datetime import datetime,timezone
    bars=parse_binance_usdm_klines(_bundled_rows(),symbol="BTCUSDT",interval="15m",
        retrieved_at=datetime(2026,12,26,0,0,2,tzinfo=timezone.utc),require_contiguous=True).bars
    utc=timezone.utc;start=datetime(2026,10,1,tzinfo=utc);end=datetime(2026,12,25,tzinfo=utc)
    return session_feature_ablation([b for b in bars if start<=b.timestamp<end],start=start,
        validation=datetime(2026,11,8,tzinfo=utc),holdout=datetime(2026,11,16,tzinfo=utc),end=end,resources=budget(detect()),crypto=True)
