"""Offline challenger: causal score/volatility features, expanding fit, no execution."""
import argparse, csv, json, math, sys
from datetime import datetime, timezone
from collections import defaultdict
from ict_smc_quant.historical_data import parse_binance_usdm_klines
from ict_smc_quant.scanner import scan_bars

def run(rows):
    bars=parse_binance_usdm_klines(rows,symbol="BTCUSDT",interval="15m",retrieved_at=datetime(2026,12,26,tzinfo=timezone.utc),require_contiguous=True).bars
    by=defaultdict(list)
    for c in scan_bars(bars): by[c.detected_at].append(c)
    samples=[]
    for i in range(20,len(bars)-5):
        if not by[bars[i].timestamp]: continue
        c=sorted(by[bars[i].timestamp],key=lambda c:(-c.evidence_score,c.setup_type,c.direction))[0]
        d=1 if c.direction=="bullish" else -1
        vol=sum(abs(math.log(bars[j].close/bars[j-1].close)) for j in range(i-13,i+1))/14
        trend=d*math.log(bars[i].close/bars[i-20].close)
        x=(int(c.evidence_score//10),int(vol>=0.002),int(trend>0),d)
        gross=d*math.log(bars[i+5].close/bars[i+2].open)
        samples.append((i,x,gross))
    def metrics(rs):
        nav=peak=1.; dd=0.
        for r in rs:
            nav*=math.exp(r); peak=max(peak,nav); dd=max(dd,1-nav/peak)
        return dict(n=len(rs),win_rate=sum(r>0 for r in rs)/len(rs) if rs else None,net_return=nav-1,drawdown=dd)
    folds=[]
    for start in range(2880,len(bars)-1343,1344):
        groups=defaultdict(list)
        for i,x,g in samples:
            if i+5<start: groups[x].append(g-0.0006)
        # Fixed prior and threshold; no test-set tuning.
        means={x:sum(v)/(len(v)+20) for x,v in groups.items() if len(v)>=30}
        result={}
        for cost in (6,12):
            for mode in ("baseline","challenger"):
                rs=[]; next_i=start
                for i,x,g in samples:
                    if i<next_i or i+5>=start+1344: continue
                    if mode=="challenger" and means.get(x,0)<=0.0006: continue
                    rs.append(g-cost/10000); next_i=i+6
                result[f"{mode}_{cost}"]=metrics(rs)
        folds.append(dict(start=start,trained_groups=len(means),results=result))
    return dict(folds=folds,warning="Research proxy; closed-trade drawdown, no funding or risk sizing; not promotion evidence.")
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("csv")
    p.add_argument("--legacy",action="store_true",help="Historical unguarded diagnostic only")
    a=p.parse_args()
    with open(a.csv,newline="") as f: rows=list(csv.reader(f))[1:]
    if a.legacy:
        print(json.dumps(run(rows),indent=2))
    else:
        from ict_smc_quant.replay import guarded_expectancy_research
        bars=parse_binance_usdm_klines(rows,symbol="BTCUSDT",interval="15m",retrieved_at=datetime(2026,12,26,tzinfo=timezone.utc),require_contiguous=True).bars
        print(json.dumps({str(c):guarded_expectancy_research(bars,cost_bps=c) for c in (6,12)},indent=2))
