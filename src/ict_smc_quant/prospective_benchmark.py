"""Frozen forward directional controls. Local receipts only, no orders or model promotion."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone, timedelta
import hashlib
import json
from math import isfinite
from pathlib import Path

from .contracts import MarketBar
from .quant_evidence import ema_features
from .native_mt5_probe import _safe_path

PROTOCOL = "forward-daily-controls-v1"
SOURCES = {"EURUSD":"TICKERLAYER_FX","XAUUSD":"TICKERLAYER_COMMODITIES","BTCUSDT":"BINANCE_FUTURES_USDM"}
DAY_MS = 86400000
MIN_HOURS, MAX_HOURS = 24,30
STRESS_BPS = 20
MAX_QUOTE_AGE_MS = 15000


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()


def stamp(ms):
    if type(ms) is not int or ms<=0:raise ValueError("invalid event timestamp")
    return datetime.fromtimestamp(ms/1000,timezone.utc)


def quote(raw, *, symbol, now):
    if symbol not in SOURCES:raise ValueError("unknown benchmark instrument")
    received=raw["received_ms"]
    q=raw["data"]["result"] if symbol=="BTCUSDT" else raw["data"]
    event=q["time"] if symbol=="BTCUSDT" else q["timestamp"]
    b,a=(float(q["bidPrice"]),float(q["askPrice"])) if symbol=="BTCUSDT" else (float(q["bid"]),float(q["ask"]))
    now_ms=int(now.timestamp()*1000)
    stamp(received);stamp(event)
    if q["symbol"]!=symbol or not all(map(isfinite,(b,a))) or not 0<b<=a:
        raise ValueError("invalid instrument quote")
    if not event <= received <= now_ms or now_ms-event>MAX_QUOTE_AGE_MS:
        raise ValueError("stale or future quote")
    return dict(symbol=symbol,venue=SOURCES[symbol],event_ms=event,received_ms=received,bid=b,ask=a,source_sha256=digest(q))


def signals(raw, *, symbol, now):
    """Fixed trailing 300 completed days; canonical causal SMA-seeded EMA."""
    src=SOURCES[symbol]
    rows=raw["result"] if symbol=="BTCUSDT" else raw["results"]
    if symbol!="BTCUSDT" and (raw.get("symbol")!=symbol or raw.get("next_offset") is not None):
        raise ValueError("wrong history or incomplete page")
    bars=[];previous=None
    for r in rows:
        if symbol=="BTCUSDT":
            t,o,h,l,c=int(r[0]),*(float(x) for x in r[1:5])
            if int(r[6])!=t+DAY_MS-1:raise ValueError("invalid kline close")
        else:t,o,h,l,c=r["t"],*(float(r[k]) for k in ("o","h","l","c"))
        ts=stamp(t)
        if t%DAY_MS or (previous is not None and t<=previous):raise ValueError("daily history unordered or unaligned")
        previous=t
        if ts+timedelta(days=1)>now:continue
        if min(o,h,l,c)<=0:raise ValueError("nonpositive history")
        bars.append(MarketBar(symbol,src,"1d",ts,now,o,h,l,c))
    bars=bars[-300:]
    if len(bars)!=300:raise ValueError("300 complete bars required")
    allowed=1 if symbol=="BTCUSDT" else 4
    if any((b.timestamp-a.timestamp).days>allowed for a,b in zip(bars,bars[1:])):
        raise ValueError("daily history gap")
    if now-(bars[-1].timestamp+timedelta(days=1))>timedelta(days=allowed):
        raise ValueError("stale daily history")
    ema=ema_features(bars,now)
    sign=lambda x:(x>0)-(x<0)
    return {"directions":{"ema50_200":sign(ema[50]-ema[200]),"momentum252":sign(bars[-1].close-bars[-253].close)},
            "bar_count":len(bars),"last_completed_open":bars[-1].timestamp.isoformat(),
            "history_sha256":digest([[b.timestamp.isoformat(),b.open,b.high,b.low,b.close] for b in bars])}


def issue(symbol, history, raw_quote, *, now):
    if now.utcoffset()!=timedelta(0):raise ValueError("UTC issue time required")
    q=quote(raw_quote,symbol=symbol,now=now);s=signals(history,symbol=symbol,now=now)
    body={"protocol":PROTOCOL,"symbol":symbol,"venue":SOURCES[symbol],"issued_at":now.isoformat(),
          "quote":q,"signal":s,"outcome_min_hours":MIN_HOURS,"outcome_max_hours":MAX_HOURS,
          "extra_stress_bps":STRESS_BPS,"adverse_carry_bps_per_day":1,
          "order_authority":False,"strategy_qualified":False}
    return dict(body,receipt_id=digest(body))


def verify(receipt):
    body={k:v for k,v in receipt.items() if k!="receipt_id"}
    if (receipt.get("receipt_id")!=digest(body) or receipt["protocol"]!=PROTOCOL or
        receipt["symbol"] not in SOURCES or receipt["venue"]!=SOURCES[receipt["symbol"]] or
        receipt["outcome_min_hours"]!=MIN_HOURS or receipt["outcome_max_hours"]!=MAX_HOURS or
        receipt["extra_stress_bps"]!=STRESS_BPS or receipt["adverse_carry_bps_per_day"]!=1 or
        receipt["order_authority"] is not False or receipt["strategy_qualified"] is not False):
        raise ValueError("invalid sealed benchmark receipt")
    d=receipt["signal"]["directions"]
    if set(d)!={"ema50_200","momentum252"} or any(type(x) is not int or x not in (-1,0,1) for x in d.values()):
        raise ValueError("invalid benchmark directions")
    return receipt


def resolve(receipt, raw_quote, *, now):
    r=verify(receipt)
    elapsed=(now-datetime.fromisoformat(r["issued_at"])).total_seconds()/3600
    if elapsed<MIN_HOURS:return {"status":"not_due"}
    out={"protocol":PROTOCOL,"issue_receipt_id":r["receipt_id"],"symbol":r["symbol"],"venue":r["venue"],
         "reviewed_at":now.isoformat(),"elapsed_hours":elapsed,"order_authority":False,"strategy_qualified":False}
    if elapsed>MAX_HOURS:
        result=dict(out,status="missed_outcome_window",scores={})
    else:
        q=quote(raw_quote,symbol=r["symbol"],now=now)
        if stamp(q["event_ms"])<datetime.fromisoformat(r["issued_at"])+timedelta(hours=MIN_HOURS):
            return {"status":"not_due"}
        entry=r["quote"];scores={}
        for name,d in r["signal"]["directions"].items():
            if not d:scores[name]=None;continue
            p0,p1=(entry["ask"],q["bid"]) if d==1 else (entry["bid"],q["ask"])
            gross=d*(p1-p0)/p0*10000
            scores[name]={"direction":d,"quote_to_quote_bps":gross,
                          "stressed_bps":gross-STRESS_BPS-elapsed/24}
        result=dict(out,status="observed",exit_quote=q,scores=scores)
    return dict(result,receipt_id=digest(result))


def load(path):
    path=_safe_path(path)
    if not path.is_file() or path.stat().st_size>4*1024*1024:raise ValueError("missing or oversized evidence file")
    return json.loads(path.read_text(encoding="utf-8"))


def save(path, doc):
    with _safe_path(path).open("x",encoding="utf-8") as f:
        json.dump(doc,f,indent=2,sort_keys=True,allow_nan=False);f.write("\n")


def cycle(folder, inputs, *, now):
    folder=_safe_path(folder);folder.mkdir(parents=True,exist_ok=True)
    results=[];pending=set()
    # Resolve first. A missed observation is recorded, never reconstructed.
    for path in sorted(folder.glob("issue-*.json")):
        r=verify(load(path));outpath=folder/("outcome-"+r["receipt_id"]+".json")
        if outpath.exists():
            prev=load(outpath)
            if prev.get("receipt_id")!=digest({k:v for k,v in prev.items() if k!="receipt_id"}) or prev.get("issue_receipt_id")!=r["receipt_id"]:
                raise ValueError("invalid outcome archive")
            continue
        try:
            res=resolve(r,inputs.get(r["symbol"],{}).get("quote"),now=now)
            if res["status"]!="not_due":save(outpath,res);results.append(res)
            else:pending.add(r["symbol"])
        except (ValueError,KeyError,TypeError):
            pending.add(r["symbol"]);results.append({"symbol":r["symbol"],"status":"outcome_quote_unavailable"})
    for symbol in SOURCES:
        path=folder/f"issue-{now.date().isoformat()}-{symbol}.json"
        if path.exists():verify(load(path));continue
        if symbol in pending:
            results.append({"symbol":symbol,"status":"prior_outcome_pending"});continue
        try:
            x=inputs[symbol];r=issue(symbol,x["history"],x["quote"],now=now)
            save(path,r);results.append(r)
        except (ValueError,KeyError,TypeError):results.append({"symbol":symbol,"status":"issue_data_unavailable"})
    return {"protocol":PROTOCOL,"results":results,"order_authority":False,"actual_fills":0}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--input",type=Path,required=True);p.add_argument("--state-dir",type=Path,required=True);a=p.parse_args()
    inputs=load(a.input);out=cycle(a.state_dir,inputs,now=datetime.now(timezone.utc))
    print(json.dumps(out,indent=2,allow_nan=False))


if __name__=="__main__":main()
