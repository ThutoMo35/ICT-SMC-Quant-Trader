"""Frozen EURUSD/XAUUSD January/July 2024 prior-viewed development archive."""
import argparse
from datetime import date
from pathlib import Path
import json
from ema20_histdata_development import ticks
from ema20_histdata_matrix import study
from ict_smc_quant.tick_data import sha256_file
from ict_smc_quant.orb_matched_control import matched_days,summarize_matched_days,PLAN

PLAN_SHA="222637818bbdb1783ed7a8242a1162ae1be93a5c72ad9e5cf2c51a78d5c6ec2e"
EPOCHS=((date(2024,1,1),date(2024,2,1)),(date(2024,7,1),date(2024,8,1)))

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("eurusd_directory",type=Path)
    parser.add_argument("xauusd_directory",type=Path)
    parser.add_argument("output",type=Path)
    args=parser.parse_args()
    location=Path(__file__).resolve().parents[1]
    if sha256_file(location/"docs/research/2026-12-31-orb-matched-control-plan.md")!=PLAN_SHA:
        raise ValueError("preregistered plan changed")
    reports=[]
    for instrument,root in (("EURUSD",args.eurusd_directory),("XAUUSD",args.xauusd_directory)):
        expected,clock,_=study(instrument)
        if sha256_file(root/"clock-review.json")!=clock:raise ValueError("clock review changed")
        manifest=[];days=[]
        for start,end in EPOCHS:
            month=start.strftime("%Y%m")
            path=root/f"{instrument}_{month}.zip";digest=expected[month]
            if sha256_file(path)!=digest:raise ValueError("archive changed")
            rows=matched_days(ticks(path,month,digest,instrument=instrument),instrument=instrument,
                              source_id="HistData",start=start,end=end)
            days.extend(rows)
            manifest.append(dict(month=month,first_date=start.isoformat(),end_exclusive=end.isoformat(),
                                 source_sha256=digest,planned_sessions=len(rows),
                                 complete_sessions=sum(r["status"]=="complete" for r in rows)))
            print(instrument,manifest[-1],flush=True)
        summary=summarize_matched_days(days,instrument=instrument,expected_epochs=EPOCHS)
        reports.append(dict(instrument=instrument,clock_review_sha256=clock,
                            archives=manifest,summary=summary,day_receipts=days))
        print(instrument,summary["status"],summary["complete_sessions"],flush=True)
    report=dict(protocol=PLAN,plan_sha256=PLAN_SHA,mode="prior_viewed_development_reference_only",
                actual_receipt_time_verified=False,holdout_accessed=False,execution_authorized=False,
                promotion_allowed=False,source_code_sha256=sha256_file(location/"src/ict_smc_quant/orb_matched_control.py"),
                script_sha256=sha256_file(Path(__file__)),reports=reports)
    args.output.write_text(json.dumps(report,sort_keys=True,indent=2,allow_nan=False)+"\n")
if __name__=="__main__":main()
