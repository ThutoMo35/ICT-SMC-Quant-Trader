"""Checksum-verified prior-only calibration study; no holdout opened."""
import argparse
from datetime import timedelta
from hashlib import sha256
import json
from pathlib import Path

from ict_smc_quant.nested_stage1 import (CalibrationFold, CALIBRATION_PROTOCOL,
    fixed_calibration_development, validate_calibration_plan)
from ict_smc_quant.stacked_learning import Observation
from ict_smc_quant.protected_horizon import replay
from scripts.nested_stage1_validation import _time
from scripts.protected_horizon_validation import load,SYMBOLS
from scripts.protected_meta_validation import eligible_rows,FEATURES


def parse_plan(raw,expected_sha):
    if type(raw) is not bytes or len(raw)>65536 or sha256(raw).hexdigest()!=expected_sha:
        raise ValueError("predeclared plan checksum mismatch")
    p=json.loads(raw)
    if (set(p)!={"protocol","symbol","data_start","lockbox_start","study_end","embargo_seconds","families","folds"}
            or p["protocol"]!=CALIBRATION_PROTOCOL or p["symbol"] not in SYMBOLS
            or type(p["embargo_seconds"]) is not int or not isinstance(p["families"],list)
            or not isinstance(p["folds"],list)):
        raise ValueError("invalid fixed calibration plan")
    start,lock,end=(_time(p[k]) for k in ("data_start","lockbox_start","study_end"))
    if (not start<lock<end or any(t.day!=1 or t.hour or t.minute or t.second or t.microsecond for t in (start,lock,end))
            or end-start>timedelta(days=366*4) or (end-lock)/(end-start)<.15):
        raise ValueError("monthly development and at least 15% untouched lockbox required")
    gap=timedelta(seconds=p["embargo_seconds"])
    if not all(set(f)=={"calibration_start","outer_start","outer_end"} for f in p["folds"]):
        raise ValueError("invalid calibration fold schema")
    folds=tuple(CalibrationFold(*(_time(f[k]) for k in ("calibration_start","outer_start","outer_end")))
                for f in p["folds"])
    folds,families=validate_calibration_plan(folds,lock,gap,p["families"])
    if any(f.calibration_start-gap<=start for f in folds):
        raise ValueError("calibration plan lacks earlier available training")
    return p,start,lock,end,gap,folds,families


def run(root,raw,expected_sha):
    p,start,lock,end,gap,folds,families=parse_plan(raw,expected_sha)
    bars,funding,sources=load(root,p["symbol"],start,lock)
    matched=eligible_rows(bars,replay(bars,funding,"1h","scanner"))
    obs=[Observation(r["signal_available_at"],r["at"]+timedelta(seconds=2),tuple(x),int(y))
         for r,x,y in matched if r["at"]+timedelta(seconds=2)<lock]
    result=fixed_calibration_development(obs,folds=folds,lockbox_start=lock,embargo=gap,families=families)
    from ict_smc_quant import protected_horizon,scanner,contracts,data_pipeline,historical_data
    paths=(Path(__file__),Path(__file__).with_name("nested_stage1_validation.py"),
           Path(__file__).with_name("protected_horizon_validation.py"),Path(__file__).with_name("protected_meta_validation.py"),
           *(Path(m.__file__) for m in (protected_horizon,scanner,contracts,data_pipeline,historical_data)))
    result.update(predeclared_plan=p,plan_sha256=expected_sha,source_hashes={x.name:sha256(x.read_bytes()).hexdigest() for x in paths},
        development_sources=sources,development_bars=len(bars),development_funding_events=len(funding),
        features=FEATURES,label_basis="20bps adverse funding protected scanner OHLC proxy net-positive outcome",
        label_provenance="historical_proxy_not_broker_fill",holdout_accessed=False)
    return result


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir",type=Path,required=True)
    parser.add_argument("--plan",type=Path,required=True)
    parser.add_argument("--sha256",required=True)
    parser.add_argument("--output",type=Path,required=True)
    a=parser.parse_args()
    if a.output.exists():raise FileExistsError("immutable calibration result")
    result=run(a.data_dir,a.plan.read_bytes(),a.sha256)
    with a.output.open("x",encoding="utf-8") as f:json.dump(result,f,indent=2,allow_nan=False)
