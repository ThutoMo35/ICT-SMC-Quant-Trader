"""Audit gaps in the exact prior-viewed Gold archives without strategy evaluation."""
import argparse
from datetime import datetime
import json
from pathlib import Path
from ema20_histdata_development import ticks,NY,UTC
from ema20_histdata_matrix import study
from ict_smc_quant.poi_development import ArchiveQuotes
from ict_smc_quant.quote_calendar_coverage import review_quote_gaps
from ict_smc_quant.tick_data import sha256_file

MONTHS=("202401","202407")

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory",type=Path)
    parser.add_argument("output",type=Path)
    args=parser.parse_args()
    if args.output.exists():raise FileExistsError(args.output)
    expected,clock,_=study("XAUUSD")
    if sha256_file(args.directory/"clock-review.json")!=clock:
        raise ValueError("reviewed clock receipt changed")
    files={m:args.directory/f"XAUUSD_{m}.zip" for m in MONTHS}
    if any(sha256_file(files[m])!=expected[m] for m in MONTHS):
        raise ValueError("reviewed archive changed")
    reports=[]
    for month in MONTHS:
        year,mon=int(month[:4]),int(month[4:])
        start=datetime(year,mon,1,tzinfo=NY).astimezone(UTC)
        end=datetime(year,mon+1,1,tzinfo=NY).astimezone(UTC)
        archive=ArchiveQuotes(ticks(files[month],month,expected[month],instrument="XAUUSD"),
                              instrument="XAUUSD",venue="HistData",source_id="HistData",
                              file_sha256=expected[month],start=start,end=end)
        # Provider FAQ describes potential pauses and sparse quotes but supplies
        # no exact historical venue-specific dated quote calendar.
        report=review_quote_gaps(archive)
        report.update(month=month,tick_count=len(archive.times),start_utc=start.isoformat(),
                      end_utc=end.isoformat())
        reports.append(report)
        print(month,report["gap_count"],report["milliseconds_by_state"],flush=True)
        del archive
    root=Path(__file__).resolve().parents[1]
    result=dict(mode="prior_viewed_archive_gap_diagnostic_only",clock_review_sha256=clock,
                source_review="https://www.histdata.com/f-a-q/",
                calendar_verified=False,closed_intervals_inferred=False,
                code_sha256=sha256_file(root/"src/ict_smc_quant/quote_calendar_coverage.py"),
                runner_sha256=sha256_file(Path(__file__)),strategy_retested=False,
                execution_authorized=False,promotion_allowed=False,reports=reports)
    with args.output.open("x",encoding="utf-8") as stream:
        json.dump(result,stream,indent=2,sort_keys=True,allow_nan=False)
        stream.write("\n")

if __name__=="__main__":main()
