"""Matched, strictly chronological meta-label experiment on protected scanner.

One fixed model, no search; every challenger opportunity is a subset of the
baseline's nonoverlapping executions. Never routes an order or changes risk.
"""
from datetime import datetime, timezone, timedelta
from math import log
from statistics import mean, pstdev
from hashlib import sha256
from pathlib import Path
import argparse
import json

from ict_smc_quant.data_pipeline import fractional_difference
from ict_smc_quant.protected_horizon import replay, metrics, weekly_lower, heldout_pass
from ict_smc_quant.validation import binary_brier_score
from scripts.protected_horizon_validation import load

UTC=timezone.utc
START=datetime(2021,1,1,tzinfo=UTC)
SPLIT=datetime(2021,7,1,tzinfo=UTC)
END=datetime(2022,1,1,tzinfo=UTC)
SYMBOL="BTCUSDT"
THRESHOLD=.65
FEATURES=("ffd_log_close","signed_1h_log_return","signed_5h_log_return",
          "signed_20h_log_return","volatility_20h","volatility_ratio_5_20",
          "signed_distance_sma50","direction")
GAP=timedelta(hours=24)


def eligible_rows(bars,records):
    """Compute causal features at signal availability; label is *net* positivity."""
    p=[log(x.close) for x in bars]
    ffd=fractional_difference(p,.4,threshold=1e-4,full_window=True)
    returns=[0.]+[b-a for a,b in zip(p,p[1:])]
    rows=[]
    for r in records:
        i=r["signal_index"]
        if i<50 or ffd[i] is None:
            continue
        d=r["direction"]; vol=pstdev(returns[i-19:i+1])
        if not vol:
            continue
        x=[ffd[i],d*returns[i],d*(p[i]-p[i-5]),d*(p[i]-p[i-20]),
           vol,pstdev(returns[i-4:i+1])/vol,
           d*(bars[i].close/mean(b.close for b in bars[i-49:i+1])-1),d]
        rows.append((r,x,int(r["log_account_proxy"]["20"]>0)))
    return rows


def fit_past_only(rows, cutoff):
    """Only use fully resolved opportunities before a 24-hour embargo gap."""
    from sklearn.ensemble import RandomForestClassifier
    past=[(r,x,y) for r,x,y in rows if r["signal_available_at"]<cutoff-GAP and r["at"]<cutoff-GAP]
    if len(past)<100 or len({y for _,_,y in past})<2:
        raise ValueError("insufficient past-only two-class training evidence")
    model=RandomForestClassifier(n_estimators=200,max_depth=4,min_samples_leaf=15,random_state=42,n_jobs=1)
    model.fit([x for _,x,_ in past],[y for _,_,y in past])
    return model,len(past),mean(y for _,_,y in past)


def diagnostic(train_root,test_root):
    train,funding,sources=load(train_root,SYMBOL,START,SPLIT)
    train_records=replay(train,funding,"1h","scanner")
    model,n,prior=fit_past_only(eligible_rows(train,train_records),SPLIT)
    # Holdout is opened only after frozen model fit. Historical data is not
    # a prospective live test; prior user experiments may have seen this year.
    test,test_funding,test_sources=load(test_root,SYMBOL,SPLIT,END)
    records=replay(test,test_funding,"1h","scanner")
    matched=eligible_rows(test,records)
    if not matched:
        raise ValueError("no matched holdout candidates after warmup")
    probs=model.predict_proba([x for _,x,_ in matched])[:,list(model.classes_).index(1)]
    baseline=[r for r,_,_ in matched]
    chosen=[r for (r,_,_),p in zip(matched,probs) if p>=THRESHOLD]
    labels=[y for _,_,y in matched]
    bm=metrics(baseline,SPLIT,END); cm=metrics(chosen,SPLIT,END)
    lower=weekly_lower(chosen,SPLIT,END)
    brier=binary_brier_score(probs,labels); prior_brier=binary_brier_score([prior]*len(labels),labels)
    qualified=heldout_pass(cm["20"],lower) and brier<prior_brier and cm["20"]["compounded_return"]>bm["20"]["compounded_return"]
    return dict(protocol="protected-meta-v1",symbol=SYMBOL,features=FEATURES,threshold=THRESHOLD,
                model="fixed RandomForestClassifier; no parameter search; no HMM claim",
                training_period=[START.isoformat(),SPLIT.isoformat()],test_period=[SPLIT.isoformat(),END.isoformat()],
                training_bars=len(train),test_bars=len(test),training_funding_events=len(funding),
                test_funding_events=len(test_funding),training_examples=n,training_prior=prior,
                test_baseline_candidates=len(records),test_matched_candidates=len(baseline),
                accepted_candidates=len(chosen),baseline=bm,challenger=cm,
                brier=brier,prior_brier=prior_brier,weekly_block_lower=lower,
                historical_gate_pass=qualified,promotion_allowed=False,execution_authorized=False,
                sources=sources+test_sources,
                limitations="Historical OHLC stop-first, 6/12/20bps + adverse funding, no actual fills, fixed baseline opportunities; classifier uncalibrated, not a prospective forward test.")


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("train_root",type=Path);p.add_argument("test_root",type=Path);p.add_argument("output",type=Path)
    a=p.parse_args()
    result=diagnostic(a.train_root,a.test_root)
    result["protocol_sha256"]=sha256(Path(__file__).read_bytes()).hexdigest()
    a.output.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
