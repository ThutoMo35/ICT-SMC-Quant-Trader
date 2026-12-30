"""Predeclared nested development on a separately supplied checksum-verified H1 archive.
Never opens the final 15% calendar lockbox, changes execution rules, or promotes a model.
"""
import argparse
from datetime import datetime,timedelta
from hashlib import sha256
import json
from pathlib import Path

from ict_smc_quant.nested_stage1 import OuterFold,nested_development,validate_plan,PROTOCOL
from ict_smc_quant.stacked_learning import Observation
from ict_smc_quant.protected_horizon import replay
from scripts.protected_horizon_validation import load,SYMBOLS
from scripts.protected_meta_validation import eligible_rows,FEATURES


def _time(value):
    t=datetime.fromisoformat(value)
    if t.utcoffset()!=timedelta(0):raise ValueError("plan requires UTC")
    return t


def parse_plan(raw,expected_sha):
    if len(raw)>65536 or sha256(raw).hexdigest()!=expected_sha:
        raise ValueError("predeclared plan checksum mismatch")
    p=json.loads(raw)
    if (set(p)!={"protocol","symbol","data_start","lockbox_start","study_end","embargo_seconds","families","outer_folds"}
            or p["protocol"]!=PROTOCOL or p["symbol"] not in SYMBOLS
            or type(p["embargo_seconds"]) is not int or not isinstance(p["families"],list)):
        raise ValueError("invalid stage1 plan")
    start,lock,end=(_time(p[k]) for k in ("data_start","lockbox_start","study_end"))
    if (not start<lock<end or any(t.day!=1 or t.hour or t.minute or t.second or t.microsecond for t in (start,lock,end))
            or (end-start)>timedelta(days=366*4) or (end-lock)/(end-start)<.15):
        raise ValueError("complete monthly development and at least 15% calendar lockbox required")
    gap=timedelta(seconds=p["embargo_seconds"])
    if not all(set(f)=={"start","end","inner_boundaries"} for f in p["outer_folds"]):
        raise ValueError("invalid outer fold schema")
    folds=tuple(OuterFold(_time(f["start"]),_time(f["end"]),tuple(_time(t) for t in f["inner_boundaries"])) for f in p["outer_folds"])
    folds,families=validate_plan(folds,lock,gap,p["families"])
    if any(f.inner_boundaries[0]<=start for f in folds):
        raise ValueError("inner validation begins before available training")
    return p,start,lock,end,gap,folds,families


def run(root,raw,expected_sha):
    p,start,lock,end,gap,folds,families=parse_plan(raw,expected_sha)
    # Only monthly development archive members are accessed. No holdout path
    # is accepted. Labels resolve after the historical simulated exit receipt.
    bars,funding,sources=load(root,p["symbol"],start,lock)
    matched=eligible_rows(bars,replay(bars,funding,"1h","scanner"))
    obs=[Observation(r["signal_available_at"],r["at"]+timedelta(seconds=2),tuple(x),int(y))
         for r,x,y in matched if r["at"]+timedelta(seconds=2)<lock]
    result=nested_development(obs,folds=folds,lockbox_start=lock,embargo=gap,families=families,
        feature_names=FEATURES,feature_scope=f"BINANCE_FUTURES_USDM|{p['symbol']}|1h|protected-ffd-v1")
    from ict_smc_quant import protected_horizon,scanner,contracts,data_pipeline,historical_data
    paths=(Path(__file__),Path(__file__).with_name("protected_horizon_validation.py"),
        Path(__file__).with_name("protected_meta_validation.py"),
        *(Path(m.__file__) for m in (protected_horizon,scanner,contracts,data_pipeline,historical_data)))
    result.update(predeclared_plan=p,plan_sha256=expected_sha,source_hashes={x.name:sha256(x.read_bytes()).hexdigest() for x in paths},
        development_sources=sources,development_bars=len(bars),development_funding_events=len(funding),
        features=FEATURES,label_basis="20bps adverse funding protected scanner OHLC proxy net-positive outcome, historical receipt convention",
        label_provenance="historical_proxy_not_broker_fill",holdout_accessed=False)
    return result


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir",type=Path,required=True);parser.add_argument("--plan",type=Path,required=True)
    parser.add_argument("--sha256",required=True);parser.add_argument("--output",type=Path,required=True)
    a=parser.parse_args()
    with a.output.open("x",encoding="utf-8") as f:
        json.dump(run(a.data_dir,a.plan.read_bytes(),a.sha256),f,indent=2,allow_nan=False)
