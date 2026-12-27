"""Read-only MT5 historical bar snapshot collector; no account or order export."""
import argparse
import csv
import hashlib
import json
import math
from datetime import datetime, timezone
from pathlib import Path
import tempfile

SYMBOLS = ("XAUUSD","EURUSD","GBPUSD","USDJPY","USDCHF","AUDUSD","USDCAD","NZDUSD")
PERIODS = {"M1":60,"M5":300,"M15":900,"M30":1800,"H1":3600,"H4":14400,"D1":86400}

def collect(m, output, count, suffix):
    now = datetime.now(timezone.utc)
    output.mkdir(parents=True, exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix=now.strftime("%Y%m%dT%H%M%SZ-"), dir=output))
    results = []
    for symbol in SYMBOLS:
        actual = symbol + suffix
        if not m.symbol_select(actual, True):
            results.append({"symbol":symbol,"status":"symbol_unavailable"})
            continue
        for period, seconds in PERIODS.items():
            entry = {"symbol":symbol,"broker_symbol":actual,"timeframe":period}
            try:
                # Position zero may be incomplete, including on weekends.
                rates = m.copy_rates_from_pos(actual, getattr(m,"TIMEFRAME_"+period), 1, count)
                if rates is None or len(rates)==0:
                    raise ValueError("no historical bars returned")
                rows = []
                previous = -1
                for bar in rates:
                    stamp = int(bar["time"])
                    o,h,l,c = (float(bar[k]) for k in ("open","high","low","close"))
                    tv,spread,rv = (int(bar[k]) for k in ("tick_volume","spread","real_volume"))
                    if stamp <= previous or stamp+seconds > now.timestamp() or not all(math.isfinite(x) and x>0 for x in (o,h,l,c)) or h<max(o,l,c) or l>min(o,h,c) or min(tv,spread,rv)<0:
                        raise ValueError("invalid or unavailable bar")
                    previous = stamp
                    rows.append((datetime.fromtimestamp(stamp,timezone.utc).isoformat(),o,h,l,c,tv,spread,rv))
                path = folder / (symbol+"_"+period+".csv")
                with path.open("x",newline="",encoding="utf-8") as f:
                    writer=csv.writer(f)
                    writer.writerow(("time_utc","open","high","low","close","tick_volume","spread_points","real_volume"))
                    writer.writerows(rows)
                entry.update(status="saved",rows=len(rows),first=rows[0][0],last=rows[-1][0],file=path.name,sha256=hashlib.sha256(path.read_bytes()).hexdigest(),point=float(m.symbol_info(actual).point))
            except Exception as exc:
                entry.update(status="failed",reason=type(exc).__name__+": "+str(exc))
            results.append(entry)
            print(symbol,period,entry["status"],entry.get("rows",0),flush=True)
    manifest={"source":"local MT5 terminal","retrieved_at":now.isoformat(),"requested_bars_per_series":count,"training_allowed":False,"redistribution_verified":False,"availability_timestamps_verified":False,"datasets":results}
    (folder/"manifest.json").write_text(json.dumps(manifest,indent=2),encoding="utf-8")
    print("Snapshot:",folder)
    return 0 if all(x["status"]=="saved" for x in results) else 2

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--count",type=int,default=10000)
    p.add_argument("--suffix",default="")
    a=p.parse_args()
    if not 1<=a.count<=100000:
        p.error("count must be 1..100000")
    import MetaTrader5 as m
    if not m.initialize():
        raise SystemExit("MT5 initialization failed")
    try:
        t=m.terminal_info()
        if not t or not t.connected:
            raise SystemExit("MT5 terminal not connected")
        return collect(m,a.output,a.count,a.suffix)
    finally:
        m.shutdown()

if __name__=="__main__":
    raise SystemExit(main())
