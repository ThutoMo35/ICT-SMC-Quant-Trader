"""Research-only replay. No account or order interfaces."""
import argparse, csv, hashlib, json, math
from datetime import datetime, timezone
from collections import defaultdict
from ict_smc_quant.historical_data import parse_binance_usdm_klines
from ict_smc_quant.scanner import scan_bars, ScannerConfig

def evaluate(bars, candidates, start, end, cost, delay=1):
    by_time=defaultdict(list)
    for c in candidates:
        by_time[c.detected_at].append(c)
    i=max(20,start)
    nav=peak=1.0
    dd=0.0
    returns=[]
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
        nav*=math.exp(r)
        peak=max(peak,nav)
        dd=max(dd,1-nav/peak)
        i+=delay+4
    return dict(n=len(returns),conflicting_bars_skipped=conflicts,win_rate=sum(r>0 for r in returns)/len(returns) if returns else None,
                compounded_return=nav-1,max_closed_trade_drawdown=dd,
                mean_log_return=sum(returns)/len(returns) if returns else None)

def run(rows,symbol,cutoff,original=False):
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
    return dict(symbol=symbol,rows=len(bars),digest=batch.content_sha256,
        scanner_sha256=hashlib.sha256(__import__("inspect").getsource(__import__("ict_smc_quant.scanner",fromlist=["scan_bars"])).encode()).hexdigest(),
        first=bars[0].timestamp.isoformat(),last=bars[-1].timestamp.isoformat(),
        mode="original optimistic next-open comparison" if original else "conservative second-next-open fixed-rule rolling evaluation",
        folds=[dict(name=n,start=bars[s].timestamp.isoformat(),end=bars[e-1].timestamp.isoformat(),
                    costs={str(c):evaluate(bars,candidates,s,e,c,1 if original else 2) for c in (0,6,12)}) for n,s,e in windows])

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("csv")
    p.add_argument("--symbol",default="BTCUSDT")
    p.add_argument("--cutoff",required=True)
    p.add_argument("--original",action="store_true")
    a=p.parse_args()
    with open(a.csv,newline="") as f:
        rows=list(csv.reader(f))[1:]
    print(json.dumps(run(rows,a.symbol,datetime.fromisoformat(a.cutoff),a.original),indent=2))
