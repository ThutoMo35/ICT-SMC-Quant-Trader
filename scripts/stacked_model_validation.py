"""Frozen independent base learners and dependent OOF meta on protected ETH."""
from datetime import datetime,timedelta,timezone
from pathlib import Path
from hashlib import sha256
import argparse,json
from importlib.metadata import version
from scripts.protected_horizon_validation import load
from scripts.protected_meta_validation import eligible_rows
from ict_smc_quant.protected_horizon import replay,metrics,weekly_lower,heldout_pass
from ict_smc_quant.stacked_learning import Observation,fit_stack,evaluate_stack,THRESHOLD

UTC=timezone.utc
START=datetime(2024,1,1,tzinfo=UTC);END=datetime(2024,7,1,tzinfo=UTC)
TEST_START=datetime(2024,10,1,tzinfo=UTC);TEST_END=datetime(2025,1,1,tzinfo=UTC)
CUTS=[datetime(2024,m,1,tzinfo=UTC) for m in (3,4,5,7)]
SYMBOL="ETHUSDT"
ROOT=Path(__file__).resolve().parents[1]

def fingerprint():
    # Link exact protocol and causal label/model code; no loading serialized models.
    paths=["docs/research/2026-12-28-stack-protocol.txt","scripts/stacked_model_validation.py","scripts/protected_meta_validation.py",
           "scripts/protected_horizon_validation.py","src/ict_smc_quant/stacked_learning.py","src/ict_smc_quant/ml_catalogue.py",
           "src/ict_smc_quant/protected_horizon.py","src/ict_smc_quant/data_pipeline.py","src/ict_smc_quant/neural_ecosystem.py"]
    return sha256(b"".join((ROOT/p).read_bytes() for p in paths)).hexdigest()

def prepared(root,start,end):
    bars,funding,sources=load(root,SYMBOL,start,end)
    rr=eligible_rows(bars,replay(bars,funding,"1h","scanner"))
    matched=[(r,Observation(r["signal_available_at"],r["at"]+timedelta(seconds=2),tuple(x),int(y)))
             for r,x,y in rr if r["at"]+timedelta(seconds=2)<end]
    return [r for r,_ in matched],[o for _,o in matched],sources,len(bars),len(funding)

def develop(root):
    _,obs,sources,n,nf=prepared(root,START,END)
    stack=fit_stack(obs,CUTS)
    return stack,dict(protocol="independent-dependent-stack-v1",code_sha256=fingerprint(),
                      environment={p:version(p) for p in ("numpy","scikit-learn","scipy","threadpoolctl")},
                      source_evidence=sources,development_bars=n,development_funding=nf,
                      stack=stack.receipt,holdout_accessed=False)

def evaluate(root,test,receipt_bytes,expected):
    if sha256(receipt_bytes).hexdigest()!=expected:raise ValueError("development receipt checksum mismatch")
    wanted=json.loads(receipt_bytes)
    if wanted.get("code_sha256")!=fingerprint() or wanted.get("holdout_accessed") is not False:raise ValueError("invalid frozen development")
    stack,current=develop(root)
    # JSON normalizes tuples. Exact weight fingerprints establish fixed models.
    if json.loads(json.dumps(current,allow_nan=False))!=wanted:raise ValueError("development reproduction mismatch")
    records,obs,sources,n,nf=prepared(test,TEST_START,TEST_END)
    result,prob=evaluate_stack(stack,obs)
    baseline=metrics(records,TEST_START,TEST_END)
    results={}
    for name,p in prob.items():
        chosen=[r for r,on in zip(records,p>=THRESHOLD) if on]
        m=metrics(chosen,TEST_START,TEST_END);lower=weekly_lower(chosen,TEST_START,TEST_END)
        results[name]=dict(metrics=m,weekly_lower=lower,net_risk_screen=heldout_pass(m["20"],lower))
    gate=bool(result["predictive_gate"] and results["stack"]["net_risk_screen"]
              and results["stack"]["metrics"]["20"]["compounded_return"]>baseline["20"]["compounded_return"])
    return dict(protocol="independent-dependent-stack-v1",development_sha256=expected,holdout_accessed=True,
                test_bars=n,test_funding=nf,sources=sources,baseline=baseline,evaluation=result,policies=results,
                historical_gate_pass=gate,promotion_allowed=False,execution_authorized=False,
                limitations="Historical OHLC protected proxy, explicit adverse funding plus costs; no actual fills; models fixed before evaluation; historical data not guaranteed globally unseen.")

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("stage",choices=["develop","evaluate"]);p.add_argument("development",type=Path);p.add_argument("output",type=Path)
    p.add_argument("--holdout",type=Path);p.add_argument("--receipt",type=Path);p.add_argument("--sha256")
    a=p.parse_args()
    with a.output.open("x") as f:
        out=develop(a.development)[1] if a.stage=="develop" else evaluate(a.development,a.holdout,a.receipt.read_bytes(),a.sha256)
        json.dump(out,f,indent=2,allow_nan=False)
