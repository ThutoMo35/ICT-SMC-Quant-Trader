"""Fixed, read-only protected baseline vs frozen and monthly adaptive meta filter."""
from datetime import datetime,timedelta,timezone
from pathlib import Path
from hashlib import sha256
from statistics import mean
import argparse,json

from scripts.protected_horizon_validation import load
from scripts.protected_meta_validation import eligible_rows
from scripts.independent_model_tuning import fit,scores,environment_versions
from ict_smc_quant.protected_horizon import replay,metrics

UTC=timezone.utc
DEV_START=datetime(2025,1,1,tzinfo=UTC)
DEV_END=datetime(2025,7,1,tzinfo=UTC)
TEST_START=datetime(2026,1,1,tzinfo=UTC)
TEST_END=datetime(2026,7,1,tzinfo=UTC)
GAP=timedelta(hours=24)
LOOKBACK=timedelta(days=365)
THRESHOLD=.55
MODEL=("forest",3)

def past(rows,cutoff,rolling=True):
    lo=cutoff-LOOKBACK if rolling else datetime.min.replace(tzinfo=UTC)
    return [(r,x,y) for r,x,y in rows if lo<=r["signal_available_at"]<cutoff-GAP and r["at"]<cutoff-GAP]

def select_month(rows,start,stop):
    return [(r,x,y) for r,x,y in rows if start<=r["signal_available_at"]<stop]

def boundaries(start,end):
    t=start
    while t<end:
        after=(t.replace(day=28)+timedelta(days=4)).replace(day=1)
        yield t,after
        t=after

def predict(model,prior,rows):
    if not rows:return [],None
    score,probs=scores(model,prior,rows)
    return [r for (r,_,_),p in zip(rows,probs) if p>=THRESHOLD],score

def run(root):
    first,ff,fs=load(root,"BTCUSDT",DEV_START,DEV_END)
    dev=eligible_rows(first,replay(first,ff,"1h","scanner"))
    initial=past(dev,DEV_END,False)
    static,prior=fit(MODEL,initial)
    # Lock the initial model and policy before opening evaluation archives.
    # Fit periodically on prior resolved outcomes only, including abstained
    # opportunities (counterfactual paper labels, not actual fills).
    second,sf,ss=load(root,"BTCUSDT",TEST_START,TEST_END)
    test=eligible_rows(second,replay(second,sf,"1h","scanner"))
    base=[r for r,_,_ in test]
    fixed=[]; adaptive=[]; months=[]
    for start,end in boundaries(TEST_START,TEST_END):
        month=select_month(test,start,end)
        f,fscores=predict(static,prior,month); fixed.extend(f)
        train=past(dev+test,start)
        a=[]; ascores=None
        if len(train)>=100 and len({y for _,_,y in train})==2:
            model,rate=fit(MODEL,train)
            a,ascores=predict(model,rate,month)
        adaptive.extend(a)
        # Monthly grouping is by signal time, not exit date. Whole-period
        # metrics still use actual modeled resolution date.
        def sum_log(rs):return sum(r["log_account_proxy"]["20"] for r in rs)
        months.append(dict(start=start.isoformat(),training_n=len(train),opportunities=len(month),
            fixed_n=len(f),adaptive_n=len(a),baseline_net_log=sum_log([r for r,_,_ in month]),
            fixed_net_log=sum_log(f),adaptive_net_log=sum_log(a),fixed_score=fscores,adaptive_score=ascores))
    return dict(protocol="protected-hybrid-adaptive-v1",model=MODEL,threshold=THRESHOLD,
        versions=environment_versions(),training_window=[DEV_START.isoformat(),DEV_END.isoformat()],
        evaluation_window=[TEST_START.isoformat(),TEST_END.isoformat()],development_bars=len(first),
        evaluation_bars=len(second),development_funding=len(ff),evaluation_funding=len(sf),
        training_examples=len(initial),test_examples=len(test),
        development_baseline=metrics([r for r,_,_ in dev],DEV_START,DEV_END),
        baseline=metrics(base,TEST_START,TEST_END),frozen=metrics(fixed,TEST_START,TEST_END),
        adaptive=metrics(adaptive,TEST_START,TEST_END),monthly=months,sources=fs+ss,
        historical_forward_replay=True,prospective=False,promotion_allowed=False,execution_authorized=False,
        limitations="No quotes or actual fills; fixed costs and adverse funding, nonoverlapping baseline opportunities, no Jul-Dec 2025 training observations; predictions are uncalibrated.")

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("root",type=Path);p.add_argument("output",type=Path)
    a=p.parse_args()
    result=run(a.root)
    result["script_sha256"]=sha256(Path(__file__).read_bytes()).hexdigest()
    with a.output.open("x") as f:json.dump(result,f,indent=2,allow_nan=False)
