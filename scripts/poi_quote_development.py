"""Frozen, prior-viewed HistData XAUUSD January/July 2024 quote replay only."""
import argparse
from datetime import datetime
import json
from pathlib import Path
from ema20_histdata_development import ticks,NY,UTC
from ema20_histdata_matrix import study
from ict_smc_quant.poi_development import ArchiveQuotes,run_archive
from ict_smc_quant.tick_data import sha256_file

PLAN_SHA="ba121a614d6e5ea809db517757d1f4db48e442c4b3943c6fe96dcd0dcfe5c801"
MONTHS=("202401","202407")


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory",type=Path)
    parser.add_argument("output",type=Path)
    args=parser.parse_args()
    if args.output.exists():raise FileExistsError(args.output)
    root=Path(__file__).resolve().parents[1]
    expected,clock,_=study("XAUUSD")
    if (sha256_file(root/"docs/research/2027-01-01-poi-quote-development-plan.md")!=PLAN_SHA
            or sha256_file(args.directory/"clock-review.json")!=clock):
        raise ValueError("plan or verified clock receipt changed")
    # Check both archive hashes before performing any strategy evaluation.
    files={month:args.directory/f"XAUUSD_{month}.zip" for month in MONTHS}
    if any(sha256_file(files[m])!=expected[m] for m in MONTHS):
        raise ValueError("reviewed archive changed")
    reports=[]
    for month in MONTHS:
        year,mon=int(month[:4]),int(month[4:])
        start=datetime(year,mon,1,tzinfo=NY).astimezone(UTC)
        end=datetime(year,mon+1,1,tzinfo=NY).astimezone(UTC)
        archive=ArchiveQuotes(ticks(files[month],month,expected[month],instrument="XAUUSD"),
            instrument="XAUUSD",venue="HistData",source_id="HistData",file_sha256=expected[month],
            start=start,end=end)
        report=run_archive(archive);report["month"]=month
        reports.append(report)
        print(month,report["tick_count"],report["completed_bid_bars"],flush=True)
        for pair in report["pairs"]:print(pair["higher_tf"],pair["lower_tf"],pair["summary"],flush=True)
        del archive
    result=dict(protocol=PLAN_SHA,mode="prior_viewed_development_reference_only",clock_review_sha256=clock,
                source_code_sha256=sha256_file(root/"src/ict_smc_quant/poi_development.py"),
                detector_sha256=sha256_file(root/"src/ict_smc_quant/poi_sequence.py"),
                quote_replay_sha256=sha256_file(root/"src/ict_smc_quant/quote_exit_replay.py"),
                runner_sha256=sha256_file(Path(__file__)),holdout_accessed=False,execution_authorized=False,
                promotion_allowed=False,reports=reports)
    with args.output.open("x",encoding="utf-8") as stream:
        json.dump(result,stream,indent=2,sort_keys=True,allow_nan=False)
        stream.write("\n")

if __name__=="__main__":main()
