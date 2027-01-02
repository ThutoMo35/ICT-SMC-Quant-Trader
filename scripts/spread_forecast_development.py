"""Previously reviewed EURUSD quote-archive development only, no holdout."""
import argparse
from datetime import datetime,timedelta,timezone
from pathlib import Path
import json

from ema20_histdata_development import EXPECTED,CLOCK_SHA,ticks
from ict_smc_quant.tick_data import sha256_file
from ict_smc_quant.spread_forecast import TimedSpreadQuote,aggregate_spread_windows,evaluate_spread_forecasts

UTC=timezone.utc
# Frozen before this cost forecast's first evaluation; source archives
# have previously been viewed by other research, not an untouched test.
SCOPES={"202401":(datetime(2024,1,22,tzinfo=UTC),datetime(2024,1,31,tzinfo=UTC)),
        "202407":(datetime(2024,7,1,tzinfo=UTC),datetime(2024,7,11,tzinfo=UTC))}
GAP_SECONDS=60

def selected(path,month,digest,start,end):
    for q in ticks(path,month,digest):
        if q.timestamp>=end:break
        if q.timestamp>=start-timedelta(seconds=GAP_SECONDS):
            yield TimedSpreadQuote(q,"HistData",q.timestamp,"archive_event_time_assumption")

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("directory",type=Path)
    p.add_argument("output",type=Path);a=p.parse_args()
    if sha256_file(a.directory/"clock-review.json")!=CLOCK_SHA:
        raise ValueError("archive clock evidence changed")
    all_rows=[];summary=[]
    for month,(start,end) in SCOPES.items():
        archive=a.directory/f"EURUSD_{month}.zip"
        if sha256_file(archive)!=EXPECTED[month]:
            raise ValueError("archive digest mismatch")
        rows=aggregate_spread_windows(selected(archive,month,EXPECTED[month],start,end),
            instrument="EURUSD",venue="HistData",source_id="HistData",receipt_basis="archive_event_time_assumption",
            start=start,end=end,as_of=end,max_gap_seconds=GAP_SECONDS)
        all_rows.extend(rows);summary.append(dict(month=month,windows=len(rows),
            complete=sum(w.status=="complete" for w in rows),incomplete=sum(w.status=="incomplete" for w in rows),
            archive_sha256=EXPECTED[month],start=start.isoformat(),end=end.isoformat()))
        print(summary[-1],flush=True)
    start,end=SCOPES["202407"]
    comparisons=[evaluate_spread_forecasts(all_rows,start=start,end=end,horizon_bars=h) for h in (1,4)]
    out=dict(mode="prior_viewed_development_reference_only",instrument="EURUSD",venue="HistData",
             actual_receipt_time_verified=False,clock_review_sha256=CLOCK_SHA,epochs=summary,
             horizons=comparisons,holdout_accessed=False,actual_broker_fill_verified=False,
             execution_authorized=False,promotion_allowed=False)
    a.output.write_text(json.dumps(out,indent=2,allow_nan=False))
    print(json.dumps(comparisons,indent=2))
if __name__=="__main__":main()
