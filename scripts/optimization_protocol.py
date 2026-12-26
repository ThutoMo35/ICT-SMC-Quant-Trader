"""Exploratory sensitivity on previously inspected folds, never a fresh holdout."""
import csv,sys,json,math,random,statistics,time
from collections import defaultdict
from datetime import datetime,timezone
from ict_smc_quant.historical_data import parse_binance_usdm_klines
from ict_smc_quant.scanner import scan_bars

def run(rows):
    start_time=time.perf_counter()
    bars=parse_binance_usdm_klines(rows,symbol="BTCUSDT",interval="15m",retrieved_at=datetime(2026,12,26,tzinfo=timezone.utc),require_contiguous=True).bars
    by=defaultdict(list)
    for c in scan_bars(bars): by[c.detected_at].append(c)
    samples=[]
    for i in range(20,len(bars)-5):
        if not by[bars[i].timestamp]: continue
        c=sorted(by[bars[i].timestamp],key=lambda c:(-c.evidence_score,c.setup_type,c.direction))[0]
        d=1 if c.direction=="bullish" else -1
        vol=sum(abs(math.log(bars[j].close/bars[j-1].close)) for j in range(i-13,i+1))/14
        x=(int(c.evidence_score//10),int(vol>=.002),int(d*math.log(bars[i].close/bars[i-20].close)>0),d)
        samples.append((i,x,d*math.log(bars[i+5].close/bars[i+2].open)))
    def metrics(trades):
        nav=peak=1.; dd=0.; curve=[]; daily=defaultdict(float)
        for i,r in trades:
            nav*=math.exp(r); peak=max(peak,nav); dd=max(dd,1-nav/peak)
            curve.append([bars[i+5].timestamp.isoformat(),nav])
            daily[bars[i+5].timestamp.date()]+=r
        rs=[r for _,r in trades]; losses=-sum(r for r in rs if r<0)
        days=sorted({b.timestamp.date() for b in bars[2880:2880+6*1344]})
        dr=[daily[d] for d in days]
        sd=statistics.stdev(dr) if len(dr)>1 else 0
        rng=random.Random(42); boot=[]
        if dr:
            for _ in range(1000):
                sample=[]
                while len(sample)<len(dr):
                    j=rng.randrange(len(dr)); sample.extend(dr[(j+k)%len(dr)] for k in range(7))
                boot.append(math.expm1(sum(sample[:len(dr)])))
        boot.sort()
        return dict(n=len(rs),return_net=nav-1,drawdown_closed=dd,win_rate=sum(r>0 for r in rs)/len(rs) if rs else None,expectancy_log=statistics.mean(rs) if rs else None,profit_factor=sum(r for r in rs if r>0)/losses if losses else None,sharpe_daily_log=statistics.mean(dr)/sd*math.sqrt(365) if sd else None,largest_abs_trade=max(map(abs,rs),default=0),bootstrap_95=[boot[25],boot[974]] if boot else None,equity_curve=curve)
    out={}
    for threshold in (None,.0004,.0006,.0008):
        for cost in (6,12,20):
            trades=[]
            for s in range(2880,len(bars)-1343,1344):
                groups=defaultdict(list)
                for i,x,g in samples:
                    if i+5<s: groups[x].append(g-.0006)
                means={x:sum(v)/(len(v)+20) for x,v in groups.items() if len(v)>=30}
                nxt=s
                for i,x,g in samples:
                    if i<nxt or i+5>=s+1344: continue
                    if threshold is not None and means.get(x,0)<=threshold: continue
                    trades.append((i,g-cost/10000)); nxt=i+6
            out[f"{threshold}_{cost}"]=metrics(trades)
    return dict(exploratory=True,results=out,runtime_seconds=time.perf_counter()-start_time,limitations="Closed-trade unit-notional equity, fixed costs, overlapping training labels; no actual funding, sizing or intrabar risk replay.")
if __name__=="__main__":
    with open(sys.argv[1]) as f: rows=list(csv.reader(f))[1:]
    result=run(rows)
    with open("optimization_results.json","w") as f: json.dump(result,f)
    print(json.dumps({**result,"results":{k:{a:b for a,b in v.items() if a!="equity_curve"} for k,v in result["results"].items()}},indent=2))
