"""Read the two prevalidated EURUSD development archives only (no orders)."""
import argparse
from datetime import datetime,timezone
from pathlib import Path
from zoneinfo import ZoneInfo
from zipfile import ZipFile
import hashlib
import json

from ict_smc_quant.ema20_channel import replay_channel_ticks
from ict_smc_quant.tick_data import TickQuote,sha256_file

NY=ZoneInfo("America/New_York")
UTC=timezone.utc
EXPECTED={
    "202401":"9a4ae15d87abff93311cc60adf7fe83de9078664c6baaf2984fcc70f160b3da9",
    "202407":"d46ff671cd5fd65c605d7c03496217dcbca3ed39086dc3afe202f193f518442c",
}
PLAN_SHA="7137c37bc9892bcdba1ee07108f509e915ccba45f0d1b7b6a770e2f0234aaf85"
CLOCK_SHA="5955b1e971ad9850c972b16dab346e58293aa1b1353933003b57fb5dbe65703e"


def ticks(path,month,digest,*,instrument="EURUSD"):
    # Only reviewed scopes; caller binds archive and clock receipt. Neither
    # instrument's Jan/Jul files crosses a DST transition.
    if instrument not in ("EURUSD","XAUUSD") or month not in EXPECTED:
        raise ValueError("unreviewed development scope")
    with ZipFile(path) as archive:
        name=f"DAT_ASCII_{instrument}_T_{month}.csv"
        previous=None; minute_key=None; minute=None
        with archive.open(name) as stream:
            for seq,line in enumerate(stream):
                raw,bid,ask,vol=line.decode("ascii").strip().split(",")
                if len(raw)!=18 or raw[8]!=" " or raw[:6]!=month:
                    raise ValueError("unvalidated clock/file scope")
                key=raw[:13]
                if key!=minute_key:
                    minute=datetime.strptime(key,"%Y%m%d %H%M").replace(tzinfo=NY).astimezone(UTC)
                    minute_key=key
                ts=minute.replace(second=int(raw[13:15]),microsecond=int(raw[15:])*1000)
                if previous is not None and ts<=previous:
                    raise ValueError("nonmonotonic clock-reviewed archive")
                previous=ts
                yield TickQuote(instrument,"HistData",ts,float(bid),float(ask),0.,0.,seq,digest)


def main():
    p=argparse.ArgumentParser()
    p.add_argument("directory",type=Path)
    p.add_argument("output",type=Path)
    a=p.parse_args()
    source=Path(__file__).resolve().parents[1]
    if (sha256_file(source/"docs/research/2026-12-30-ema20-channel-m5-plan.md")!=PLAN_SHA
            or sha256_file(a.directory/"clock-review.json")!=CLOCK_SHA):
        raise ValueError("plan/clock evidence digest mismatch")
    runs=[]
    for month,digest in EXPECTED.items():
        path=a.directory/f"EURUSD_{month}.zip"
        if sha256_file(path)!=digest:
            raise ValueError("development archive checksum mismatch")
        yr,m=int(month[:4]),int(month[4:])
        start=datetime(yr,m,1,tzinfo=NY).astimezone(UTC)
        end=datetime(yr,m+1,1,tzinfo=NY).astimezone(UTC)
        # Separate months as separate scopes. Quote granularity for THIS research
        # source, not a verified broker tradable tick size or contract.
        r=replay_channel_ticks(ticks(path,month,digest),instrument="EURUSD",
            venue="HistData",source_id="HistData",start=start,end=end,tick_size=.00001)
        r.update(month=month,archive_sha256=digest,clock_review_sha256=CLOCK_SHA,
                 broker_tick_spec_verified=False,quote_granularity_assumption=.00001)
        runs.append(r)
        print({k:r[k] for k in ("month","tick_count","completed_bid_bars","gap_count_gt_60s","signals",
                                   "event_counts","closed_trades","unresolved","halted_after_unresolved")},flush=True)
    out=dict(plan_sha256=PLAN_SHA,holdout_accessed=False,mode="development_sample_reference_only",
             source_code_sha256=sha256_file(source/"src/ict_smc_quant/ema20_channel.py"),
             script_sha256=sha256_file(Path(__file__)),runs=runs,execution_authorized=False,promotion_allowed=False)
    a.output.write_text(json.dumps(out,indent=2,allow_nan=False))


if __name__=="__main__":
    main()
