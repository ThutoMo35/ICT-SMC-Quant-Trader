"""Research-only diagnostics; overlapping labels are not portfolio returns."""
import csv,json,sys,math,random
from collections import defaultdict
from datetime import datetime,timezone
from ict_smc_quant.historical_data import parse_binance_usdm_klines
from ict_smc_quant.scanner import scan_bars

def run(rows):
    bars=parse_binance_usdm_klines(rows,symbol="BTCUSDT",interval="15m",retrieved_at=datetime(2026,12,26,tzinfo=timezone.utc),require_contiguous=True).bars
    idx={b.timestamp:i for i,b in enumerate(bars)}
    all_samples=[]; chosen={}
    for c in scan_bars(bars):
        i=idx[c.detected_at]
        if i<20 or i+5>=len(bars): continue
        d=1 if c.direction=="bullish" else -1
        vol=sum(abs(math.log(bars[j].close/bars[j-1].close)) for j in range(i-13,i+1))/14
        x=(int(c.evidence_score//10),int(vol>=.002),int(d*math.log(bars[i].close/bars[i-20].close)>0),d)
        g=d*math.log(bars[i+5].close/bars[i+2].open)
        item=(i,x,g,c.setup_type)
        all_samples.append(item)
        key=(-c.evidence_score,c.setup_type,c.direction)
        if i not in chosen or key<chosen[i][0]: chosen[i]=(key,item)
    samples=[chosen[i][1] for i in sorted(chosen)]
    rng=random.Random(42); out=[]
    for s in range(2880,len(bars)-1343,1344):
        groups=defaultdict(list)
        for i,x,g,t in samples:
            if i+5<s: groups[x].append(g-.0006)
        means={x:sum(v)/(len(v)+20) for x,v in groups.items() if len(v)>=30}
        for session in (False,True):
            eligible=lambda i:s<=i and i+5<s+1344 and (not session or bars[i+2].timestamp.astimezone(timezone.utc).hour==14)
            pool=[a for a in samples if eligible(a[0])]
            selected=[]; nxt=s
            for i,x,g,t in pool:
                if i>=nxt and means.get(x,0)>.0006: selected.append(g-.0006); nxt=i+6
            n=len(selected); controls=[]
            if n:
                for _ in range(500):
                    # Random priority, then enforce identical non-overlap and count.
                    picked=[]
                    for i,x,g,t in rng.sample(pool,len(pool)):
                        if all(abs(i-j)>=6 for j,_ in picked): picked.append((i,g-.0006))
                        if len(picked)==n: break
                    if len(picked)==n: controls.append(sum(g for _,g in picked))
            diagnostics=defaultdict(list)
            for i,x,g,t in all_samples:
                if eligible(i): diagnostics[t].append(g-.0006)
            out.append(dict(fold=s,session=session,selected=n,selected_log_return=sum(selected),random_trials=len(controls),random_fraction_beaten=sum(v<sum(selected) for v in controls)/len(controls) if controls else None,all_signal_diagnostics={str(t):dict(n=len(v),win_rate=sum(g>0 for g in v)/len(v),mean_net_log_return=sum(v)/len(v)) for t,v in diagnostics.items()}))
    return out
if __name__=="__main__":
    with open(sys.argv[1]) as f: rows=list(csv.reader(f))[1:]
    print(json.dumps(run(rows),indent=2))
