import csv,sys,json,math
from collections import defaultdict
from datetime import datetime,timezone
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
        v=sum(abs(math.log(bars[j].close/bars[j-1].close)) for j in range(i-13,i+1))/14
        x=(int(c.evidence_score//10),int(v>=.002),int(d*math.log(bars[i].close/bars[i-20].close)>0),d)
        samples.append((i,x,d*math.log(bars[i+5].close/bars[i+2].open)))
    folds=[]
    for s in range(2880,len(bars)-1343,1344):
        groups=defaultdict(list)
        for i,x,g in samples:
            if i+5<s: groups[x].append(g-.0006)
        means={x:sum(v)/(len(v)+20) for x,v in groups.items() if len(v)>=30}
        result={}
        for session in (True,False):
            for selective in (True,False):
                for cost in (0,6,12):
                    rs=[]; nxt=s; eligible=0; rejected=0; busy=0
                    for i,x,g in samples:
                        if i<s or i+5>=s+1344: continue
                        if session and bars[i+2].timestamp.astimezone(timezone.utc).hour!=14: continue
                        eligible+=1
                        if selective and means.get(x,0)<=.0006: rejected+=1; continue
                        if i<nxt: busy+=1; continue
                        rs.append(g-cost/10000); nxt=i+6
                    nav=peak=1.; dd=0.
                    for r in rs:
                        nav*=math.exp(r); peak=max(peak,nav); dd=max(dd,1-nav/peak)
                    result[f"{'session' if session else 'all_day'}_{'selective' if selective else 'unfiltered'}_{cost}"]=dict(n=len(rs),wins=sum(r>0 for r in rs),win_rate=sum(r>0 for r in rs)/len(rs) if rs else None,net_return=nav-1,drawdown=dd,eligible=eligible,rejected=rejected,busy=busy)
        folds.append(dict(start=bars[s].timestamp.isoformat(),results=result))
    return folds
if __name__=="__main__":
    with open(sys.argv[1]) as f: rows=list(csv.reader(f))[1:]
    print(json.dumps(run(rows),indent=2))
