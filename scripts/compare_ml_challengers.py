import csv, json, math, sys
from datetime import datetime, timezone
from collections import defaultdict
import numpy as np
from sklearn.ensemble import RandomForestRegressor, HistGradientBoostingRegressor
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from ict_smc_quant.historical_data import parse_binance_usdm_klines
from ict_smc_quant.scanner import scan_bars

def run(rows):
    bars=parse_binance_usdm_klines(rows,symbol="BTCUSDT",interval="15m",retrieved_at=datetime(2026,12,26,tzinfo=timezone.utc),require_contiguous=True).bars
    by=defaultdict(list)
    for c in scan_bars(bars): by[c.detected_at].append(c)
    ids=[]; xs=[]; ys=[]
    for i in range(20,len(bars)-5):
        if not by[bars[i].timestamp]: continue
        c=sorted(by[bars[i].timestamp],key=lambda c:(-c.evidence_score,c.setup_type,c.direction))[0]
        d=1 if c.direction=="bullish" else -1
        v=np.mean([abs(math.log(bars[j].close/bars[j-1].close)) for j in range(i-13,i+1)])
        xs.append([c.evidence_score,v,d*math.log(bars[i].close/bars[i-20].close),d])
        ids.append(i); ys.append(d*math.log(bars[i+5].close/bars[i+2].open))
    ids,xs,ys=map(np.asarray,(ids,xs,ys))
    def metrics(r):
        nav=np.exp(np.r_[0,np.cumsum(r)])
        return dict(n=len(r),win_rate=float(np.mean(r>0)) if len(r) else None,net_return=float(nav[-1]-1),drawdown=float(np.max(1-nav/np.maximum.accumulate(nav))),profit_factor=float(r[r>0].sum()/(-r[r<0].sum())) if np.any(r<0) else None)
    folds=[]
    for s in range(2880,len(bars)-1343,1344):
        tr=ids+5<s; te=(ids>=s)&(ids+5<s+1344)
        models={"ridge":make_pipeline(StandardScaler(),Ridge(alpha=10)),"forest":RandomForestRegressor(n_estimators=100,max_depth=4,min_samples_leaf=30,random_state=42,n_jobs=1),"boost":HistGradientBoostingRegressor(max_iter=100,max_leaf_nodes=7,min_samples_leaf=30,l2_regularization=1,random_state=42)}
        predictions={"baseline":np.full(te.sum(),np.inf)}
        for name,m in models.items():
            m.fit(xs[tr],ys[tr]); predictions[name]=m.predict(xs[te])
        result={}
        for name,p in predictions.items():
            for cost in (0,6,12):
                selected=[]; next_i=s
                for i,g,est in zip(ids[te],ys[te],p):
                    if i<next_i or est<=.0012: continue
                    selected.append(g-cost/10000); next_i=i+6
                result[f"{name}_{cost}"]=metrics(np.array(selected))
        folds.append(dict(start=bars[s].timestamp.isoformat(),train=int(tr.sum()),test=int(te.sum()),results=result))
    return folds
if __name__=="__main__":
    with open(sys.argv[1]) as f: rows=list(csv.reader(f))[1:]
    print(json.dumps(run(rows),indent=2))
