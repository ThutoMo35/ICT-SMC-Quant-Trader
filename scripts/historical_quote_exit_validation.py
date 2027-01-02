"""Run predeclared historical quote-path diagnostics on local Binance archives.

Requires pandas (financial-agents extra) and numpy (ml extra).
No network, broker or order capability.
"""
from collections import Counter, defaultdict
from datetime import date, datetime, timezone, timedelta
from dataclasses import asdict
from pathlib import Path
from statistics import mean
from fractions import Fraction
from math import isfinite
import argparse
import csv
import hashlib
import io
import json
import zipfile

import numpy as np
import pandas as pd
from ict_smc_quant.historical_data import parse_binance_usdm_klines
from ict_smc_quant.scanner import scan_bars
from ict_smc_quant.quote_exit_replay import replay_episode, VARIANTS

SYMBOLS = ("ETHUSDT", "XRPUSDT")
DAYS = ("2024-03-11", "2024-03-14")
BASE = "https://data.binance.vision/data/futures/um/daily/"
UTC = timezone.utc
MS = 900000


def verified(root, symbol, day, kind):
    name = f"{symbol}-{'15m' if kind=='klines' else kind}-{day}.zip"
    path = root/name
    with path.open("rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    if (root/(name+".CHECKSUM")).read_text().split() != [digest, name]:
        raise ValueError(f"archive hash mismatch: {name}")
    return path, {"url": BASE+kind+"/"+symbol+"/"+("15m/" if kind=="klines" else "")+name,
                  "sha256": digest}


def episodes(bars):
    """No outcomes read here: conflicts abstain, fixed horizon prevents overlap."""
    signals = defaultdict(set)
    for c in scan_bars(bars):
        signals[c.detected_at].add(1 if c.direction == "bullish" else -1)
    out, conflicts, next_allowed = [], 0, -1
    for i in range(20,len(bars)-6):
        ds = signals.get(bars[i].timestamp, set())
        if len(ds)>1:
            conflicts += 1
            continue
        if not ds or i < next_allowed:
            continue
        entry = int(bars[i+2].timestamp.timestamp()*1000)
        if bars[i].received_at >= bars[i+2].timestamp:
            continue
        tr = [max(bars[k].high-bars[k].low,abs(bars[k].high-bars[k-1].close),
                  abs(bars[k].low-bars[k-1].close)) for k in range(i-13,i+1)]
        atr = mean(tr)
        if atr <= 0:
            continue
        out.append({"signal":bars[i].timestamp.isoformat(),"start_ms":entry,"end_ms":entry+4*MS,
                    "direction":next(iter(ds)),"atr":atr})
        next_allowed = i+7  # > previous scheduled end and 5s timeout
    return out, conflicts


def day_run(root,symbol,day):
    kp, ks = verified(root,symbol,day,"klines")
    bp, bs = verified(root,symbol,day,"bookTicker")
    with zipfile.ZipFile(kp) as z:
        with z.open(kp.stem+".csv") as f:
            reader=csv.reader(io.TextIOWrapper(f))
            header=next(reader)
            rows=list(reader) if header[0]=="open_time" else [header,*reader]
    batch=parse_binance_usdm_klines(rows,symbol=symbol,interval="15m",
        retrieved_at=datetime.now(UTC),require_contiguous=True)
    first=datetime.fromisoformat(day).replace(tzinfo=UTC)
    if len(batch.bars)!=96 or batch.bars[0].timestamp!=first or batch.bars[-1].timestamp!=first+timedelta(minutes=1425):
        raise ValueError("incomplete candle day")
    plans, conflicts=episodes(batch.bars)
    parts=[[] for _ in plans]
    n=0; in_day=0; reversals=0; last=None; invalid=0
    day_start = (first-datetime(1970,1,1,tzinfo=UTC)) // timedelta(milliseconds=1)
    day_end = day_start + 96*MS
    cols=["event_time","transaction_time","best_bid_price","best_ask_price"]
    with zipfile.ZipFile(bp) as z:
        if z.namelist()!=[bp.stem+".csv"]:
            raise ValueError("unexpected bookTicker contents")
        with z.open(bp.stem+".csv") as f:
            try:
                for chunk in pd.read_csv(f,usecols=cols,chunksize=500000,dtype={
                        "event_time":"int64","transaction_time":"int64",
                        "best_bid_price":"float64","best_ask_price":"float64"}):
                    if chunk.empty:
                        continue
                    t=chunk.event_time.to_numpy(); bt=chunk.transaction_time.to_numpy()
                    b=chunk.best_bid_price.to_numpy(); a=chunk.best_ask_price.to_numpy()
                    n+=len(t)
                    in_day+=int(np.sum((t>=day_start)&(t<day_end)))
                    reversals+=int(np.sum(t[1:]<t[:-1])) + int(last is not None and t[0]<last)
                    last=t[-1]
                    invalid+=int(np.sum((t<=0)|(bt<=0)|(t<bt)|~np.isfinite(b)|~np.isfinite(a)|(b<=0)|(a<b)))
                    for p, result in zip(plans,parts):
                        # Preserve source order, include 5s exit time tolerance.
                        mask=(t>=p["start_ms"])&(t<=p["end_ms"]+5000)
                        if np.any(mask):
                            result.append((t[mask],b[mask],a[mask]))
            except pd.errors.EmptyDataError as exc:
                raise ValueError("empty quote archive") from exc
    if invalid:
        raise ValueError(f"untrustworthy archive: {invalid} malformed quote events")
    if not n:
        raise ValueError("empty quote archive")
    # Do not assume the provider partitions by an identical event and
    # transaction date. Boundary events may exist; at least one event
    # must actually observe the requested UTC day.
    if not in_day:
        raise ValueError("no in-day quote events")
    results=[]
    for p, values in zip(plans,parts):
        arrays=[np.concatenate([x[i] for x in values]) if values else np.array([],dtype=np.int64 if i==0 else float) for i in range(3)]
        replay=replay_episode(*arrays,start_ms=p["start_ms"],end_ms=p["end_ms"],direction=p["direction"],atr=p["atr"])
        results.append({**p,"quotes":len(arrays[0]),"results":{k:asdict(v) for k,v in replay.items()}})
    print(symbol,day,n,len(plans),"reversals",reversals,flush=True)
    return {"symbol":symbol,"day":day,"quote_updates":n,"in_day_quote_updates":in_day,"event_time_reversals":reversals,
            "bars":len(batch.bars),"conflicts":conflicts,"sources":[ks,bs],"episodes":results}


COSTS = (0, 6, 12)
UNAVAILABLE = frozenset(("missing_quotes", "invalid_quote_path",
    "missing_entry_or_exit", "uncovered_quote_gap", "invalid_protection",
    "entry_protection_crossed", "unrepresentable_metrics"))
RESULT_FIELDS = frozenset(("status", "entry", "exit", "exit_time_ms",
    "entry_spread_bps", "net_bps", "net_r"))


def _finite_number(value):
    return type(value) in (int, float) and isfinite(value)


def _checked_outcome(row):
    """Normalize a serialized ExitOutcome, not a claim of an actual fill."""
    if type(row) is not dict or set(row) != RESULT_FIELDS:
        raise ValueError("invalid outcome shape")
    status = row["status"]
    if type(status) is not str:
        raise ValueError("invalid outcome status")
    bps, net_r = row["net_bps"], row["net_r"]
    if type(bps) not in (tuple, list) or type(net_r) not in (tuple, list):
        raise ValueError("invalid metric arrays")
    if status in UNAVAILABLE or status == "spread_abstention":
        if bps or net_r or any(row[k] is not None for k in ("entry", "exit", "exit_time_ms")):
            raise ValueError("unscored outcome has fill fields")
        spread = row["entry_spread_bps"]
        if status == "spread_abstention":
            if not _finite_number(spread) or spread < 0:
                raise ValueError("invalid spread abstention")
        elif spread is not None:
            raise ValueError("unavailable outcome has spread")
    elif status in ("time_exit", "stop", "target", "break_even_stop"):
        if (not all(_finite_number(row[k]) and row[k] > 0 for k in ("entry", "exit"))
                or not _finite_number(row["entry_spread_bps"]) or row["entry_spread_bps"] < 0
                or type(row["exit_time_ms"]) is not int
                or len(bps) != len(COSTS) or len(net_r) != len(COSTS)
                or not all(_finite_number(v) for v in (*bps, *net_r))
                or any(x < y for values in (bps, net_r) for x, y in zip(values, values[1:]))):
            raise ValueError("invalid scored outcome")
    else:
        raise ValueError("unknown outcome status")
    return dict(row, net_bps=tuple(bps), net_r=tuple(net_r))


def _checked_pair(results):
    if type(results) is not dict or set(results) != set(VARIANTS):
        raise ValueError("incomplete paired result")
    pair = {v: _checked_outcome(results[v]) for v in VARIANTS}
    ref, fixed, be, gated = (pair[v] for v in VARIANTS)
    if ref["status"] in UNAVAILABLE:
        if any(row != ref for row in pair.values()):
            raise ValueError("mixed paired availability")
        return pair
    if ref["status"] != "time_exit" or fixed["status"] not in ("stop", "target", "time_exit"):
        raise ValueError("invalid paired reference/protection")
    for row in (fixed, be):
        if (row["entry"] != ref["entry"] or row["entry_spread_bps"] != ref["entry_spread_bps"]
                or type(row["exit_time_ms"]) is not int or row["exit_time_ms"] > ref["exit_time_ms"]):
            raise ValueError("mismatched paired entry or horizon")
    if fixed["status"] == "time_exit" and fixed != ref:
        raise ValueError("mismatched timed exit")
    # Break-even is the same fixed arm unless it closes earlier (same-ms
    # order is possible). The gate either preserves the fixed result or
    # explicitly abstains, never manufactures an independent fill.
    if be["status"] == "break_even_stop":
        if be["exit_time_ms"] > fixed["exit_time_ms"]:
            raise ValueError("invalid ratcheted exit chronology")
    elif be != fixed:
        raise ValueError("mismatched break-even arm")
    if gated["status"] == "spread_abstention":
        if gated["entry_spread_bps"] != ref["entry_spread_bps"]:
            raise ValueError("mismatched spread abstention")
    elif gated != fixed:
        raise ValueError("mismatched spread-gated fill")
    return pair


def _empty_metrics(reason):
    return [{"cost_bps": c, "mean_bps": None, "win_rate": None,
             "profit_factor": None, "mean_net_r": None,
             "profit_factor_status": reason} for c in COSTS]


def _invalid_summary(reason="invalid_paired_outcomes"):
    # Do not turn malformed evidence into zero trades, or preserve only
    # the successful variants of a corrupted paired experiment.
    return {v: {"trades": None, "statuses": None,
                "median_entry_spread_bps": None, "metrics": _empty_metrics("invalid_history"),
                "summary_status": "invalid_history", "summary_reason": reason,
                "plan_coverage_verified": False, "observed_days": None,
                "archive_counts_consistent": False,
                "episodes": None, "unavailable_episodes": None, "spread_abstentions": None}
            for v in VARIANTS}


def _profit_factor(values):
    if not values:
        return None, "undefined_no_trades"
    wins = sum((Fraction(v) for v in values if v > 0), Fraction(0))
    losses = sum((-Fraction(v) for v in values if v < 0), Fraction(0))
    if not losses:
        return None, "undefined_no_losses" if wins else "undefined_flat"
    try:
        pf = float(wins/losses)
        if wins and pf == 0:
            return None, "unrepresentable"
        return pf, "defined"
    except OverflowError:
        return None, "unrepresentable"


_SCOPE_FIELDS = frozenset(("signal", "start_ms", "end_ms", "direction", "atr", "quotes"))
_SCOPE_ERROR = "invalid_date_or_episode_scope"


def _canonical_day(value):
    if type(value) is not str:
        raise ValueError("invalid date")
    d = date.fromisoformat(value)
    if d.isoformat() != value:
        raise ValueError("noncanonical date")
    return d


def _ordered_days(values):
    if type(values) not in (list, tuple) or not values:
        raise ValueError("invalid declared calendar")
    dates = [_canonical_day(x) for x in values]
    if any(a >= b for a, b in zip(dates, dates[1:])):
        raise ValueError("duplicate or unordered date")
    return dates


def _episode_scope(event, day, previous_end):
    if not _SCOPE_FIELDS <= event.keys():
        raise ValueError("missing episode identity")
    signal = datetime.fromisoformat(event["signal"])
    midnight = datetime.combine(day, datetime.min.time(), UTC)
    if signal.tzinfo is None or signal.utcoffset() != timedelta(0):
        raise ValueError("signal is not UTC")
    offset = signal - midnight
    # Exact integer milliseconds; no float timestamp rounding.
    ms, remainder = divmod(offset, timedelta(milliseconds=1))
    start, end = event["start_ms"], event["end_ms"]
    origin_ms = (midnight - datetime(1970, 1, 1, tzinfo=UTC)) // timedelta(milliseconds=1)
    if (remainder or ms % MS or not 20*MS <= ms <= 89*MS
            or type(start) is not int or type(end) is not int
            or start != origin_ms + ms + 2*MS or end != start + 4*MS
            or (previous_end is not None and start < previous_end + 3*MS)
            or type(event["direction"]) is not int or event["direction"] not in (-1, 1)
            or not _finite_number(event["atr"]) or event["atr"] <= 0
            or type(event["quotes"]) is not int or event["quotes"] < 0):
        raise ValueError("invalid episode scope")
    return end


def _check_exit_scope(event, pair):
    start, end = event["start_ms"], event["end_ms"]
    for row in pair.values():
        if row["net_bps"]:
            t = row["exit_time_ms"]
            if (event["quotes"] < 2 or not start <= t <= end+5000
                    or (row["status"] == "time_exit" and t < end)):
                raise ValueError("exit outside declared episode")


_ARCHIVE_COUNTS = frozenset(("quote_updates", "bars", "conflicts", "event_time_reversals"))
_ARCHIVE_SCOPE = _ARCHIVE_COUNTS | {"in_day_quote_updates", "sources"}


def _archive_counts(day):
    """Validate the supplied archive counts, not provider attestation."""
    if not _ARCHIVE_COUNTS <= day.keys():
        raise ValueError("partial archive counts")
    n, bars, conflicts, reversals = (day[k] for k in (
        "quote_updates", "bars", "conflicts", "event_time_reversals"))
    if (any(type(x) is not int for x in (n, bars, conflicts, reversals))
            or n <= 0 or bars != 96 or not 0 <= reversals < n
            or not 0 <= conflicts <= 70
            or conflicts + len(day["episodes"]) > 70):
        raise ValueError("invalid archive counts")
    episode_quotes = sum(e["quotes"] for e in day["episodes"])
    if episode_quotes > n:
        raise ValueError("episode quotes exceed archive")
    if "in_day_quote_updates" not in day:
        return False  # legacy receipt: in-day observation was not recorded
    within = day["in_day_quote_updates"]
    if type(within) is not int or not 0 < within <= n or episode_quotes > within:
        raise ValueError("invalid in-day quote counts")
    return True


def summarise(days, symbol, *, expected_days=None, require_archive_counts=False):
    """Summarize structurally valid paired historical diagnostics.

    Actual CLI day records must match the predeclared ordered calendar.
    Legacy bare pairs remain useful for arithmetic diagnostics but can
    never be reported as plan-coverage verified. A checked calendar and
    episode perimeter are not independent proof of source completeness,
    signal authenticity or broker fills.
    """
    if type(require_archive_counts) is not bool:
        return _invalid_summary("invalid_archive_counts")
    ep, scoped = [], []
    try:
        for day in days:
            if type(day) is not dict or type(day.get("symbol")) is not str:
                return _invalid_summary()
            if day["symbol"] != symbol:
                continue
            if type(day.get("episodes")) not in (list, tuple):
                return _invalid_summary()
            if any(type(event) is not dict for event in day["episodes"]):
                return _invalid_summary()
            scoped.append(day)
    except (ValueError, TypeError, OverflowError):
        return _invalid_summary()

    # Metadata cannot be partially removed to opt out of checks.
    identified = require_archive_counts or expected_days is not None or any(
        "day" in day or _ARCHIVE_SCOPE & day.keys() or any(_SCOPE_FIELDS & e.keys() for e in day["episodes"])
        for day in scoped)
    observed_days = None
    try:
        if identified:
            plan = _ordered_days(expected_days) if expected_days is not None else None
            dates = _ordered_days([day.get("day") for day in scoped])
            if plan is not None and dates != plan:
                raise ValueError("incomplete date plan")
            observed_days = len(dates)
            for day, d in zip(scoped, dates):
                previous_end = None
                for event in day["episodes"]:
                    previous_end = _episode_scope(event, d, previous_end)
    except (ValueError, TypeError, OverflowError):
        return _invalid_summary(_SCOPE_ERROR)
    try:
        archive_flags = [
            _archive_counts(day) if _ARCHIVE_SCOPE & day.keys() else False
            for day in scoped
        ]
        archive_counts_consistent = bool(archive_flags) and all(archive_flags)
        if require_archive_counts and not archive_counts_consistent:
            raise ValueError("unverified archive counts")
    except (ValueError, TypeError, OverflowError):
        return _invalid_summary("invalid_archive_counts")
    for day in scoped:
        for event in day["episodes"]:
            try:
                pair = _checked_pair(event.get("results"))
            except (ValueError, TypeError, OverflowError):
                return _invalid_summary()
            if identified:
                try:
                    _check_exit_scope(event, pair)
                except (ValueError, TypeError, OverflowError):
                    return _invalid_summary(_SCOPE_ERROR)
            ep.append(pair)
    result = {}
    for v in VARIANTS:
        all_results = [e[v] for e in ep]
        filled = [r for r in all_results if r["net_bps"]]
        table = []
        for i, c in enumerate(COSTS):
            x = [r["net_bps"][i] for r in filled]
            pf, pf_status = _profit_factor(x)
            table.append({"cost_bps": c, "mean_bps": mean(x) if x else None,
                "win_rate": sum(y > 0 for y in x)/len(x) if x else None,
                "profit_factor": pf, "mean_net_r": mean(r["net_r"][i] for r in filled) if x else None,
                "profit_factor_status": pf_status})
        spreads = sorted(r["entry_spread_bps"] for r in filled)
        n = len(spreads)
        middle = mean(spreads[(n-1)//2:n//2+1]) if n else None
        result[v] = {"trades": len(filled), "statuses": dict(Counter(x["status"] for x in all_results)),
            "median_entry_spread_bps": middle, "metrics": table,
            "summary_status": "valid" if ep else "empty", "summary_reason": None,
            "plan_coverage_verified": expected_days is not None, "observed_days": observed_days,
            "archive_counts_consistent": archive_counts_consistent,
            "episodes": len(ep), "unavailable_episodes": sum(r["status"] in UNAVAILABLE for r in all_results),
            "spread_abstentions": sum(r["status"] == "spread_abstention" for r in all_results)}
    return result


if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("folder",type=Path);p.add_argument("output",type=Path);a=p.parse_args()
    results=[day_run(a.folder,s,d) for s in SYMBOLS for d in DAYS]
    out={"protocol":"historical-quote-exit-v1","retrieved_at":datetime.now(UTC).isoformat(),
        "day_results":results,"summary":{s:summarise(results,s,expected_days=DAYS,require_archive_counts=True) for s in SYMBOLS},
        "development_only":True,"promotion_allowed":False,"execution_authorized":False}
    a.output.write_text(json.dumps(out,indent=2,allow_nan=False)+"\n")
