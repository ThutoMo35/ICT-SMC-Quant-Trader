"""Frozen standalone/combined weekday development and locked holdout."""
import argparse,json
from datetime import datetime,timezone
from hashlib import sha256
from pathlib import Path
from protected_horizon_validation import load,SYMBOLS
from ict_smc_quant.weekday_strategy import evaluate_period,day_metrics,select_weekday,qualifies,day_status,weekly_lower

UTC=timezone.utc
START=datetime(2022,7,1,tzinfo=UTC);END=datetime(2023,1,1,tzinfo=UTC)
HSTART=datetime(2025,1,1,tzinfo=UTC);HEND=datetime(2025,7,1,tzinfo=UTC)


def compact(m):
    # All meaningful shared diagnostics; retain required selection fields.
    keys=("trades","mean_log_account_proxy","win_rate","profit_factor","compounded_return",
          "max_closed_trade_drawdown","sharpe_ratio","sortino_ratio","calmar_ratio",
          "raw_kelly_fraction","quarter_kelly_diagnostic","active_entry_days","positive_active_entry_days")
    return {c:{k:z[k] for k in keys if k in z} for c,z in m.items()}


def development(root):
    results=[]
    for symbol in SYMBOLS:
        bars,funding,sources=load(root,symbol,START,END,interval="15m")
        paths=evaluate_period(bars,funding,start=START,end=END)
        cells=[]
        for (rule,day),records in paths.items():
            m=compact(day_metrics(records,START,END))
            if day!="ALL": m={"20":m["20"]}
            cells.append({"rule":rule,"weekday":day,"metrics":m,"status":day_status(m["20"]),
                          "ambiguous_exits":sum(x["ambiguous"] for x in records)})
        picked=select_weekday(cells)
        selection={k:picked[k] for k in ("rule","weekday")} if picked else None
        results.append({"symbol":symbol,"bars":len(bars),"funding_events":len(funding),"sources":sources,"cells":cells,"selected":selection})
        print(symbol,selection,flush=True)
    return {"protocol":"weekday-strategy-v1","stage":"development","venue":"BINANCE_FUTURES_USDM","period":[START.isoformat(),END.isoformat()],"results":results,
            "promotion_allowed":False,"execution_authorized":False}


def evaluation(root,raw,expected):
    if sha256(raw).hexdigest()!=expected:
        raise ValueError("discovery hash mismatch")
    dev=json.loads(raw);results=[]
    if dev["stage"]!="development" or dev["protocol"]!="weekday-strategy-v1":
        raise ValueError("invalid discovery")
    for row in dev["results"]:
        selected=select_weekday(row["cells"])
        key={k:selected[k] for k in ("rule","weekday")} if selected else None
        if key!=row["selected"]:
            raise ValueError("selection mismatch")
        if key is None:
            results.append({"symbol":row["symbol"],"holdout_accessed":False,"holdout_pass":False});continue
        bars,funding,sources=load(root,row["symbol"],HSTART,HEND,interval="15m")
        records=evaluate_period(bars,funding,start=HSTART,end=HEND,selected=key)[(key["rule"],key["weekday"])]
        m=compact(day_metrics(records,HSTART,HEND));lower=weekly_lower(records,HSTART,HEND)
        results.append({"symbol":row["symbol"],"selected":key,"sources":sources,"bars":len(bars),"funding_events":len(funding),
                        "metrics":m,"weekly_block_lower_mean_log_return":lower,"holdout_accessed":True,
                        "holdout_pass":qualifies(m["20"]) and lower is not None and lower>0})
    return {"protocol":"weekday-strategy-v1","stage":"holdout","venue":"BINANCE_FUTURES_USDM","period":[HSTART.isoformat(),HEND.isoformat()],"discovery_sha256":expected,
            "results":results,"promotion_allowed":False,"execution_authorized":False}


if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("stage",choices=["develop","evaluate"]);p.add_argument("folder",type=Path)
    p.add_argument("output",type=Path);p.add_argument("--discovery",type=Path);p.add_argument("--sha256");a=p.parse_args()
    result=development(a.folder) if a.stage=="develop" else evaluation(a.folder,a.discovery.read_bytes(),a.sha256)
    a.output.write_text(json.dumps(result,allow_nan=False,separators=(",",":"))+"\n")
