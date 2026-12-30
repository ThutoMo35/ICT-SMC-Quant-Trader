"""Preregistered fixed-model CPCV on development-only monthly USD-M archives."""
import argparse
from datetime import datetime,timedelta
from hashlib import sha256
import json
from pathlib import Path

from ict_smc_quant.combinatorial_validation import PROTOCOL,FIXED_PARAMETERS,validate_cpcv
from ict_smc_quant.stacked_learning import Observation
from ict_smc_quant.protected_horizon import replay
from scripts.protected_horizon_validation import load,SYMBOLS
from scripts.protected_meta_validation import eligible_rows,FEATURES


def _time(s):
    t=datetime.fromisoformat(s)
    if t.utcoffset()!=timedelta(0):
        raise ValueError("CPCV requires UTC")
    return t


def parse_plan(raw,expected):
    if len(raw)>65536 or sha256(raw).hexdigest()!=expected:
        raise ValueError("predeclared CPCV plan checksum mismatch")
    p=json.loads(raw)
    if (set(p)!={"protocol","symbol","data_start","lockbox_start","study_end","group_boundaries","embargo_seconds","family"}
            or p["protocol"]!=PROTOCOL or p["symbol"] not in SYMBOLS
            or p["family"] not in FIXED_PARAMETERS or type(p["embargo_seconds"]) is not int
            or not 0<p["embargo_seconds"]<=30*86400):
        raise ValueError("invalid CPCV plan")
    start,lock,end=(_time(p[k]) for k in ("data_start","lockbox_start","study_end"))
    if (not start<lock<end or any(t.day!=1 or t.hour or t.minute or t.second or t.microsecond for t in (start,lock,end))
            or end-start>timedelta(days=366*4) or (end-lock)/(end-start)<.15):
        raise ValueError("complete development months and at least 15% calendar lockbox required")
    boundaries=tuple(_time(s) for s in p["group_boundaries"])
    if len(boundaries)!=7 or boundaries[0]!=start or boundaries[-1]!=lock or any(a>=b for a,b in zip(boundaries,boundaries[1:])):
        raise ValueError("six ordered calendar groups required")
    return p,start,lock,boundaries


def run(root,raw,expected):
    p,start,lock,boundaries=parse_plan(raw,expected)
    bars,funding,sources=load(root,p["symbol"],start,lock)
    matched=eligible_rows(bars,replay(bars,funding,"1h","scanner"))
    observations=[Observation(r["signal_available_at"],r["at"]+timedelta(seconds=2),tuple(x),int(y))
                  for r,x,y in matched if r["at"]+timedelta(seconds=2)<lock]
    result=validate_cpcv(observations,boundaries=boundaries,lockbox_start=lock,
                         embargo=timedelta(seconds=p["embargo_seconds"]),family=p["family"])
    from ict_smc_quant import protected_horizon,scanner,contracts,data_pipeline,historical_data
    code_paths=(Path(__file__),Path(__file__).with_name("protected_horizon_validation.py"),
        Path(__file__).with_name("protected_meta_validation.py"),
        *(Path(m.__file__) for m in (protected_horizon,scanner,contracts,data_pipeline,historical_data)))
    result.update(plan_sha256=expected,predeclared_plan=p,development_bars=len(bars),
        development_funding_events=len(funding),development_sources=sources,features=FEATURES,
        label_basis="20bps adverse funding protected scanner OHLC proxy; not broker fill",
        # Receipt is evidence for this diagnostic only, not a model artifact.
        source_hashes={path.name:sha256(path.read_bytes()).hexdigest() for path in code_paths})
    return result


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir",type=Path,required=True)
    parser.add_argument("--plan",type=Path,required=True)
    parser.add_argument("--sha256",required=True)
    parser.add_argument("--output",type=Path,required=True)
    a=parser.parse_args()
    with a.output.open("x",encoding="utf-8") as f:
        json.dump(run(a.data_dir,a.plan.read_bytes(),a.sha256),f,indent=2,allow_nan=False)
