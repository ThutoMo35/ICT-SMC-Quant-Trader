"""Export a single LEAN OANDA or FXCM minute quote ZIP to an M15 bid chart."""
import argparse
import csv
import json
from datetime import datetime, timedelta, timezone
from io import TextIOWrapper
from itertools import groupby
from pathlib import Path
from math import isfinite
from zipfile import ZipFile
from ict_smc_quant.contracts import MarketBar
from ict_smc_quant.supply_demand import zone_snapshot


def load_day(path, venue="oanda"):
    # LEAN market-hours database defines FXCM data in fixed UTC-05, even in summer.
    source_tz = {"oanda": timezone.utc, "fxcm": timezone(timedelta(hours=-5))}[venue]
    with ZipFile(path) as archive:
        member, = archive.infolist()
        day, symbol, resolution, kind = Path(member.filename).name.split("_")
        if (resolution, kind) != ("minute", "quote.csv") or member.file_size > 2_000_000:
            raise ValueError("expected one minute quote CSV")
        start = datetime.strptime(day, "%Y%m%d").replace(tzinfo=source_tz).astimezone(timezone.utc)
        with archive.open(member) as f:
            rows = list(csv.reader(TextIOWrapper(f, encoding="utf-8-sig")))
    times = [int(r[0]) for r in rows]
    if (times != sorted(set(times)) or any(t%60000 or not 0<=t<86400000 for t in times)
            or any(len(r)!=11 for r in rows)):
        raise ValueError("bad minute sequence")
    bars = []
    for index, group in groupby(rows, key=lambda r: int(r[0])//900000):
        g = list(group)
        if len(g) != 15:
            continue
        at = start + index*timedelta(minutes=15)
        o, h, l, c = zip(*(map(float, r[1:5]) for r in g))
        if any(not all(map(isfinite, row)) or not 0 < row[2] <= min(row[0], row[3])
               <= max(row[0], row[3]) <= row[1] for row in zip(o, h, l, c)):
            raise ValueError("invalid bid candle")
        bars.append(MarketBar(symbol.upper(), venue.upper()+"-BID", "15m", at, at+timedelta(minutes=15),
                              o[0], max(h), min(l), c[-1]))
    return bars


def segments(bars):
    # Never bridge an incomplete M15 bucket or silently forward-fill quotes.
    for _, group in groupby(enumerate(bars), lambda z: z[1].timestamp - z[0]*timedelta(minutes=15)):
        yield [bar for _, bar in group]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("zip")
    parser.add_argument("--venue", choices=("oanda", "fxcm"), default="oanda")
    parser.add_argument("--cost-bps", type=float, required=True)
    parser.add_argument("--segment", type=int, default=-1, help="zero-based contiguous segment, default last")
    args = parser.parse_args()
    bars = load_day(args.zip, args.venue)
    if not bars:
        parser.error("no complete bars")
    bars = list(segments(bars))[args.segment]
    print(json.dumps(zone_snapshot(bars, as_of=bars[-1].received_at, cost_bps=args.cost_bps),
                     allow_nan=False))
