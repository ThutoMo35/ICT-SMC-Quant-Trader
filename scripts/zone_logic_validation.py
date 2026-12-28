"""Freeze development gate comparison; retrieve later archive only if qualified."""
from datetime import datetime,timezone
from pathlib import Path
from hashlib import sha256
import argparse,json
from scripts.protected_horizon_validation import load
from ict_smc_quant.zone_logic_replay import replay_zone_logic,analyze

UTC=timezone.utc
START=datetime(2021,1,1,tzinfo=UTC);SPLIT=datetime(2021,4,1,tzinfo=UTC);END=datetime(2021,7,1,tzinfo=UTC)
HOLDOUT_SPLIT=datetime(2021,10,1,tzinfo=UTC);HOLDOUT_END=datetime(2022,1,1,tzinfo=UTC)
SYMBOL="ETHUSDT"
ROOT=Path(__file__).resolve().parents[1]
def fingerprint():
    paths=("docs/research/2026-12-28-logic-gate-protocol.txt","scripts/zone_logic_validation.py",
           "src/ict_smc_quant/zone_logic_replay.py","src/ict_smc_quant/evidence_logic.py",
           "src/ict_smc_quant/entry_context.py","src/ict_smc_quant/structure_context.py","src/ict_smc_quant/protected_horizon.py")
    return sha256(b"".join((ROOT/p).read_bytes() for p in paths)).hexdigest()
def run(root,start,split,end):
    bars,funding,sources=load(root,SYMBOL,start,end,"15m")
    records,counts=replay_zone_logic(bars,funding)
    report=analyze(records,start,split,end)
    return dict(protocol="matched-zone-logic-v1",code_sha256=fingerprint(),bars=len(bars),funding_events=len(funding),
                sources=sources,counts=counts,report=report,
                period=[start.isoformat(),split.isoformat(),end.isoformat()],execution_authorized=False,promotion_allowed=False)
def evaluate(root,receipt,expected):
    if sha256(receipt).hexdigest()!=expected:raise ValueError("development receipt changed")
    d=json.loads(receipt)
    if d.get("code_sha256")!=fingerprint() or d.get("holdout_accessed") is not False:raise ValueError("invalid development receipt")
    name=d["report"]["selected"]
    if not name:return dict(status="no_candidate",holdout_accessed=False,execution_authorized=False)
    result=run(root,END,HOLDOUT_SPLIT,HOLDOUT_END)
    return dict(frozen_gate=name,holdout_accessed=True,holdout_pass=result["report"]["policies"][name]["qualified"],evaluation=result,
                development_sha256=expected,execution_authorized=False,promotion_allowed=False)
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("stage",choices=["develop","evaluate"]);p.add_argument("root",type=Path);p.add_argument("output",type=Path)
    p.add_argument("--receipt",type=Path);p.add_argument("--sha256");a=p.parse_args()
    result=dict(run(a.root,START,SPLIT,END),holdout_accessed=False) if a.stage=="develop" else evaluate(a.root,a.receipt.read_bytes(),a.sha256)
    with a.output.open("x") as f:json.dump(result,f,indent=2,allow_nan=False)
