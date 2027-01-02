"""Fixed EURUSD development-only FVG/BOS event study; no execution."""
from collections import defaultdict
from dataclasses import dataclass, replace
from datetime import timedelta
from math import exp, log
from pathlib import Path
import argparse
import json

from ema20_histdata_development import EXPECTED, CLOCK_SHA, ticks
from ict_smc_quant.contracts import MarketBar
from ict_smc_quant.portable_structure import (
    PATTERNS, POLICY, contiguous_m15_segments, observe_structure,
)
from ict_smc_quant.scanner import scan_bars
from ict_smc_quant.tick_data import sha256_file

PLAN_SHA = "0c9b16f06e33b8974cf273c554b93cd487c88f124a1abc7617ecdbd743957e1a"
STEP = timedelta(minutes=15)
GAP = timedelta(seconds=60)


@dataclass(frozen=True)
class QuoteBar:
    bar: MarketBar
    first: object
    last: object


def quote_bars(quotes):
    first = last = None
    start = None
    lo = hi = count = 0
    invalid = False
    tick_count = 0
    completed = []
    dropped = 0

    def finish():
        if first is None:
            return
        nonlocal dropped
        if invalid or start + STEP - last.timestamp > GAP:
            dropped += 1
            return
        bar = MarketBar(first.instrument, "HistData", "M15", start, start + STEP,
                        first.bid, hi, lo, last.bid, count, "tick", True,
                        first.source_file_sha256)
        completed.append(QuoteBar(bar, first, last))

    for quote in quotes:
        tick_count += 1
        t = quote.timestamp
        bucket = t.replace(minute=(t.minute//15)*15, second=0, microsecond=0)
        if bucket != start:
            finish()
            # If a gap crosses the boundary, exclude the first post-gap bar.
            invalid = t-bucket > GAP or (last is not None and t-last.timestamp > GAP)
            start = bucket
            first = quote
            lo = hi = quote.bid
            count = 0
        elif t-last.timestamp > GAP:
            invalid = True
        last = quote
        lo, hi = min(lo, quote.bid), max(hi, quote.bid)
        count += 1
    finish()
    return completed, tick_count, dropped


def summarize(returns, cost):
    net = [r-cost/10000 for r in returns]
    wins = [r for r in net if r>0]
    losses = [-r for r in net if r<0]
    nav = peak = 1.
    dd = 0.
    for r in net:
        nav *= exp(r)
        peak = max(peak,nav)
        dd = max(dd,1-nav/peak)
    return dict(n=len(net), win_rate=len(wins)/len(net) if net else None,
                mean_net_log_bps=sum(net)/len(net)*1e4 if net else None,
                log_return_pf=sum(wins)/sum(losses) if losses else None,
                pf_status="defined" if losses else "no_losses" if net else "no_trades",
                unit_notional_compounded_return=nav-1 if net else None,
                max_closed_drawdown=dd if net else None)


def replay(segment, quote_map, observations):
    by_time = defaultdict(set)
    for detected_at, direction, available_at in observations:
        by_time[detected_at].add((direction, available_at))
    returns = []
    i = 20
    while i+5<len(segment):
        choices = by_time[segment[i].timestamp]
        if len(choices)!=1:
            i+=1
            continue
        direction, available_at = next(iter(choices))
        entry = quote_map[segment[i+2].timestamp].first
        exit_ = quote_map[segment[i+5].timestamp].last
        if entry.timestamp < available_at:
            i+=1
            continue
        r = log(exit_.bid/entry.ask) if direction=="bullish" else log(entry.bid/exit_.ask)
        returns.append(r)
        i+=6
    return returns


def study(directory, month):
    digest = EXPECTED[month]
    archive = directory/f"EURUSD_{month}.zip"
    if sha256_file(archive)!=digest:
        raise ValueError("archive digest mismatch")
    quotes, count, dropped = quote_bars(ticks(archive,month,digest))
    bars = tuple(q.bar for q in quotes)
    quote_map = {q.bar.timestamp:q for q in quotes}
    observations = observe_structure(bars)
    sig = lambda xs: [(x.observation_id,x.price_score,x.zone,x.direction) for x in xs]
    for semantics,value in (("exchange_traded",1),("unknown",0),("tick",0)):
        assert sig(observations)==sig(observe_structure(replace(b,volume_type=semantics,volume=value) for b in bars))
    results = {}
    segments = contiguous_m15_segments(bars)
    for family in sorted(PATTERNS):
        geometry = [o for o in observations if o.pattern==family]
        baseline = [c for seg in segments for c in scan_bars(seg) if c.setup_type==family]
        diagnostic = {}
        for name, selected in (
            ("baseline",[(c.detected_at,c.direction,c.detected_at+STEP) for c in baseline]),
            ("geometry",[(o.detected_at,o.direction,o.available_at) for o in geometry]),
        ):
            rets = []
            for seg in segments:
                rets.extend(replay(seg,quote_map,selected))
            diagnostic[name] = dict(observations=len(selected),
                 costs={str(c):summarize(rets,c) for c in (0,6,12)})
        results[family]=diagnostic
    return dict(month=month, archive_sha256=digest, tick_count=count,
                retained_bars=len(bars), dropped_bars=dropped,
                segments=len(segments), invariance_verified=True, results=results)


def main():
    p=argparse.ArgumentParser()
    p.add_argument("directory",type=Path)
    p.add_argument("output",type=Path)
    a=p.parse_args()
    root=Path(__file__).resolve().parents[1]
    if (a.output.exists() or sha256_file(root/"docs/research/2026-12-30-portable-structure-plan.md")!=PLAN_SHA
        or sha256_file(a.directory/"clock-review.json")!=CLOCK_SHA):
        raise ValueError("output exists or plan/clock mismatch")
    results=[]
    for month in EXPECTED:
        r=study(a.directory,month)
        results.append(r)
        print(json.dumps(r,allow_nan=False),flush=True)
    receipt=dict(policy=POLICY, plan_sha256=PLAN_SHA,clock_sha256=CLOCK_SHA,
                 script_sha256=sha256_file(Path(__file__)),
                 scanner_sha256=sha256_file(root/"src/ict_smc_quant/scanner.py"),
                 geometry_sha256=sha256_file(root/"src/ict_smc_quant/portable_structure.py"),
                 mode="development_event_study",holdout_accessed=False,
                 execution_authorized=False,promotion_allowed=False,results=results)
    with a.output.open("x") as f:
        json.dump(receipt,f,indent=2,allow_nan=False)


if __name__=="__main__":
    main()
