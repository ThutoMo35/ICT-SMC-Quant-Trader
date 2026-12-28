"""Run predeclared historical quote-path diagnostics on local Binance archives.

Requires pandas (financial-agents extra) and numpy (ml extra).
No network, broker or order capability.
"""
from collections import Counter, defaultdict
from datetime import datetime, timezone, timedelta
from dataclasses import asdict
from pathlib import Path
from statistics import mean, median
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
    n=0; reversals=0; last=None; invalid=0
    cols=["event_time","transaction_time","best_bid_price","best_ask_price"]
    with zipfile.ZipFile(bp) as z:
        if z.namelist()!=[bp.stem+".csv"]:
            raise ValueError("unexpected bookTicker contents")
        with z.open(bp.stem+".csv") as f:
            for chunk in pd.read_csv(f,usecols=cols,chunksize=500000,dtype={
                    "event_time":"int64","transaction_time":"int64",
                    "best_bid_price":"float64","best_ask_price":"float64"}):
                t=chunk.event_time.to_numpy(); bt=chunk.transaction_time.to_numpy()
                b=chunk.best_bid_price.to_numpy(); a=chunk.best_ask_price.to_numpy()
                n+=len(t)
                reversals+=int(np.sum(t[1:]<t[:-1])) + int(last is not None and t[0]<last)
                last=t[-1]
                invalid+=int(np.sum((t<bt)|~np.isfinite(b)|~np.isfinite(a)|(b<=0)|(a<b)))
                for p, result in zip(plans,parts):
                    # Preserve source order, include 5s exit time tolerance.
                    mask=(t>=p["start_ms"])&(t<=p["end_ms"]+5000)
                    if np.any(mask):
                        result.append((t[mask],b[mask],a[mask]))
    if invalid:
        raise ValueError(f"untrustworthy archive: {invalid} malformed quote events")
    results=[]
    for p, values in zip(plans,parts):
        arrays=[np.concatenate([x[i] for x in values]) if values else np.array([],dtype=np.int64 if i==0 else float) for i in range(3)]
        replay=replay_episode(*arrays,start_ms=p["start_ms"],end_ms=p["end_ms"],direction=p["direction"],atr=p["atr"])
        results.append({**p,"quotes":len(arrays[0]),"results":{k:asdict(v) for k,v in replay.items()}})
    print(symbol,day,n,len(plans),"reversals",reversals,flush=True)
    return {"symbol":symbol,"day":day,"quote_updates":n,"event_time_reversals":reversals,
            "bars":len(batch.bars),"conflicts":conflicts,"sources":[ks,bs],"episodes":results}


def summarise(days,symbol):
    ep=[e for r in days if r["symbol"]==symbol for e in r["episodes"]]
    result={}
    for v in VARIANTS:
        all_results=[e["results"][v] for e in ep]
        filled=[r for r in all_results if r["net_bps"]]
        table=[]
        for i,c in enumerate((0,6,12)):
            x=[r["net_bps"][i] for r in filled]
            losses=[-y for y in x if y<0]
            table.append({"cost_bps":c,"mean_bps":mean(x) if x else None,
                "win_rate":sum(y>0 for y in x)/len(x) if x else None,
                "profit_factor":sum(y for y in x if y>0)/sum(losses) if losses else None,
                "mean_net_r":mean(r["net_r"][i] for r in filled) if x else None})
        result[v]={"trades":len(filled),"statuses":dict(Counter(x["status"] for x in all_results)),
            "median_entry_spread_bps":median(r["entry_spread_bps"] for r in filled) if filled else None,
            "metrics":table}
    return result


if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("folder",type=Path);p.add_argument("output",type=Path);a=p.parse_args()
    results=[day_run(a.folder,s,d) for s in SYMBOLS for d in DAYS]
    out={"protocol":"historical-quote-exit-v1","retrieved_at":datetime.now(UTC).isoformat(),
        "day_results":results,"summary":{s:summarise(results,s) for s in SYMBOLS},
        "development_only":True,"promotion_allowed":False,"execution_authorized":False}
    a.output.write_text(json.dumps(out,indent=2,allow_nan=False)+"\n")
