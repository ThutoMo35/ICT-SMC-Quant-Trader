"""Two-stage archive-backed cost/funding-aware protected horizon test."""
import argparse
import csv
from datetime import datetime, timedelta, timezone
from hashlib import file_digest, sha256
import io
import json
from math import isfinite
from pathlib import Path
from zipfile import ZipFile

from ict_smc_quant.historical_data import parse_binance_usdm_klines
from ict_smc_quant.protected_horizon import RULES, replay, metrics, select_development, weekly_lower, heldout_pass

UTC=timezone.utc
SYMBOLS=("BTCUSDT","ETHUSDT","XRPUSDT")
BASE="https://data.binance.vision/data/futures/um/monthly/"
D1=datetime(2023,1,1,tzinfo=UTC); D2=datetime(2023,7,1,tzinfo=UTC); D3=datetime(2024,1,1,tzinfo=UTC)
H1=datetime(2024,7,1,tzinfo=UTC); H2=datetime(2025,1,1,tzinfo=UTC)


def verified_rows(root, symbol, year, month, kind, interval="1h"):
    suffix=interval if kind=="klines" else "fundingRate"
    name=f"{symbol}-{suffix}-{year}-{month:02d}.zip"
    path=root/name
    with path.open("rb") as f:
        digest=file_digest(f,"sha256").hexdigest()
    if (root/(name+".CHECKSUM")).read_text().split()!=[digest,name]:
        raise ValueError(f"bad archive checksum {name}")
    with ZipFile(path) as z:
        if z.namelist()!=[path.stem+".csv"]:
            raise ValueError(f"unexpected archive content {name}")
        with z.open(path.stem+".csv") as f:
            reader=csv.reader(io.TextIOWrapper(f))
            header=next(reader)
            if kind=="klines":
                rows=list(reader) if header[0]=="open_time" else [header,*reader]
            else:
                if header!=["calc_time","funding_interval_hours","last_funding_rate"]:
                    raise ValueError("unexpected funding schema")
                rows=list(reader)
    return rows,{"url":BASE+kind+"/"+symbol+"/"+(interval+"/" if kind=="klines" else "")+name,"sha256":digest}


def load(root,symbol,start,end,interval="1h"):
    rows=[]; funding=[]; sources=[]; t=start
    while t<end:
        r,s=verified_rows(root,symbol,t.year,t.month,"klines",interval); rows.extend(r); sources.append(s)
        r,s=verified_rows(root,symbol,t.year,t.month,"fundingRate"); sources.append(s)
        for stamp, funding_interval, rate in r:
            epoch=datetime.fromtimestamp(int(stamp)/1000,UTC)
            v=float(rate); h=float(funding_interval)
            if not start<=epoch<end or not isfinite(v) or not isfinite(h) or not 0<h<=8:
                raise ValueError("invalid funding row")
            funding.append((epoch,v))
        t=(t.replace(day=28)+timedelta(days=4)).replace(day=1)
    batch=parse_binance_usdm_klines(rows,symbol=symbol,interval=interval,retrieved_at=datetime.now(UTC),require_contiguous=True)
    step={"1h":timedelta(hours=1),"15m":timedelta(minutes=15)}[interval]
    if (len(batch.bars)!=(end-start)//step or batch.bars[0].timestamp!=start
            or batch.bars[-1].timestamp!=end-step):
        raise ValueError("incomplete Klines")
    max_gap=timedelta(hours=8,minutes=1)
    if (not funding or funding[0][0]-start>max_gap or end-funding[-1][0]>max_gap
            or any(not timedelta(0)<y[0]-x[0]<=max_gap for x,y in zip(funding,funding[1:]))):
        raise ValueError("incomplete funding events")
    return batch.bars,funding,sources


def develop(root):
    results=[]
    for symbol in SYMBOLS:
        first=load(root,symbol,D1,D2); second=load(root,symbol,D2,D3)
        cells=[]
        for rule in RULES:
            for tf in ("1h","4h"):
                a=replay(first[0],first[1],tf,rule); b=replay(second[0],second[1],tf,rule)
                cell={"rule":rule,"timeframe":tf,"halves":[metrics(a,D1,D2),metrics(b,D2,D3)],
                      "pooled":metrics(a+b,D1,D3),"ambiguous_hour_exits":sum(x["ambiguous"] for x in a+b),
                      "gap_stops":sum(x["reason"]=="gap_stop" for x in a+b)}
                cells.append(cell)
        selected=select_development(cells)
        results.append({"symbol":symbol,"bars":len(first[0])+len(second[0]),"funding_events":len(first[1])+len(second[1]),
            "sources":first[2]+second[2],"cells":cells,
            "selected":{k:selected[k] for k in ("rule","timeframe")} if selected else None})
        print(symbol,results[-1]["selected"],flush=True)
    return {"protocol":"protected-horizon-v1","stage":"development","results":results,"promotion_allowed":False,"execution_authorized":False}


def evaluate(root,dev_bytes,expected_sha):
    if sha256(dev_bytes).hexdigest()!=expected_sha:
        raise ValueError("development selection hash mismatch")
    dev=json.loads(dev_bytes)
    if dev["protocol"]!="protected-horizon-v1" or dev["stage"]!="development":
        raise ValueError("invalid discovery receipt")
    results=[]
    for d in dev["results"]:
        selected=select_development(d["cells"])
        key={k:selected[k] for k in ("rule","timeframe")} if selected else None
        if key!=d["selected"]:
            raise ValueError("selection mismatch")
        if not key:
            results.append({"symbol":d["symbol"],"status":"no_candidate","holdout_accessed":False,"holdout_pass":False})
            continue
        bars,funding,sources=load(root,d["symbol"],H1,H2)
        r=replay(bars,funding,key["timeframe"],key["rule"])
        m=metrics(r,H1,H2)
        lower=weekly_lower(r,H1,H2)
        results.append({"symbol":d["symbol"],"selected":key,"bars":len(bars),"funding_events":len(funding),
            "sources":sources,"metrics":m,"weekly_block_lower_mean_log_return":lower,
            "ambiguous_hour_exits":sum(x["ambiguous"] for x in r),"gap_stops":sum(x["reason"]=="gap_stop" for x in r),
            "holdout_accessed":True,"holdout_pass":heldout_pass(m["20"],lower)})
    return {"protocol":"protected-horizon-v1","stage":"historical_holdout","discovery_sha256":expected_sha,
            "results":results,"promotion_allowed":False,"execution_authorized":False}


if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("stage",choices=["develop","evaluate"]);p.add_argument("folder",type=Path);p.add_argument("output",type=Path)
    p.add_argument("--discovery",type=Path);p.add_argument("--sha256");a=p.parse_args()
    out=develop(a.folder) if a.stage=="develop" else evaluate(a.folder,a.discovery.read_bytes(),a.sha256)
    a.output.write_text(json.dumps(out,separators=(",",":"),allow_nan=False)+"\n")
