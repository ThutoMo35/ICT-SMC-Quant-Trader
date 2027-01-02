"""Fixed development-only FVG reference candle replication across EURUSD/XAUUSD."""
import argparse
import json
from pathlib import Path

from ema20_histdata_development import ticks
from ema20_histdata_matrix import study as reviewed_scope
from portable_structure_development import quote_bars, replay, summarize
from ict_smc_quant.fvg_displacement import assess_fvg_displacement, POLICY
from ict_smc_quant.portable_structure import contiguous_m15_segments
from ict_smc_quant.tick_data import sha256_file

PLAN_SHA="342f173092423e46bdf3be6b4ee2336becd67b98dfa2f53d301441ae4e280aa1"
ASSETS=("EURUSD","XAUUSD")
MONTHS=("202401","202407")
POLICIES=("geometry","third_aligned","middle_aligned")


def partitions(assessments):
    result={}
    for side in ("bullish","bearish"):
        rows=[x for x in assessments if x.geometry.direction==side]
        counts=dict(both=0,third_only=0,middle_only=0,neither=0)
        for a in rows:
            key=("both" if a.third.qualifies and a.middle.qualifies else
                 "third_only" if a.third.qualifies else
                 "middle_only" if a.middle.qualifies else "neither")
            counts[key]+=1
        result[side]=counts
    return result


def observe_month(directory,instrument,month):
    expected,clock_sha,_=reviewed_scope(instrument)
    if instrument not in ASSETS or month not in MONTHS:
        raise ValueError("outside fixed development scope")
    if sha256_file(directory/"clock-review.json")!=clock_sha:
        raise ValueError("clock receipt mismatch")
    digest=expected[month]
    archive=directory/f"{instrument}_{month}.zip"
    if sha256_file(archive)!=digest:
        raise ValueError("archive digest mismatch")
    quotes,count,dropped=quote_bars(ticks(archive,month,digest,instrument=instrument))
    bars=tuple(x.bar for x in quotes)
    lookup={x.bar.timestamp:x for x in quotes}
    segments=contiguous_m15_segments(bars)
    assessments=assess_fvg_displacement(bars)
    overlap=partitions(assessments)
    results={}
    for policy in POLICIES:
        selected=[x.geometry for x in assessments if
                  policy=="geometry" or (policy=="third_aligned" and x.third.qualifies)
                  or (policy=="middle_aligned" and x.middle.qualifies)]
        observations=[(x.detected_at,x.direction,x.available_at) for x in selected]
        rets=[]
        for seg in segments:
            rets.extend(replay(seg,lookup,observations))
        results[policy]=dict(observations=len(selected),
                    costs={str(c):summarize(rets,c) for c in (0,6,12)})
    return dict(instrument=instrument,month=month,archive_sha256=digest,
                clock_review_sha256=clock_sha,tick_count=count,retained_bars=len(bars),
                dropped_bars=dropped,segments=len(segments),filter_overlap_by_direction=overlap,
                results=results)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("eurusd_dir",type=Path)
    parser.add_argument("xauusd_dir",type=Path)
    parser.add_argument("output",type=Path)
    args=parser.parse_args()
    root=Path(__file__).resolve().parents[1]
    if args.output.exists() or sha256_file(root/"docs/research/2026-12-30-fvg-displacement-plan.md")!=PLAN_SHA:
        raise ValueError("output exists or frozen plan mismatch")
    runs=[]
    for asset,directory in zip(ASSETS,(args.eurusd_dir,args.xauusd_dir),strict=True):
        for month in MONTHS:
            r=observe_month(directory,asset,month)
            runs.append(r)
            print(json.dumps(r,allow_nan=False),flush=True)
    out=dict(policy=POLICY,plan_sha256=PLAN_SHA,holdout_accessed=False,
             mode="fixed_development_event_study",promotion_allowed=False,execution_authorized=False,
             source_sha256={p:sha256_file(root/p) for p in (
                 "scripts/fvg_displacement_development.py","scripts/portable_structure_development.py",
                 "src/ict_smc_quant/fvg_displacement.py","src/ict_smc_quant/portable_structure.py",
                 "src/ict_smc_quant/scanner.py","scripts/ema20_histdata_development.py")},
             runs=runs)
    with args.output.open("x") as f:
        json.dump(out,f,indent=2,allow_nan=False)


if __name__=="__main__":
    main()
