"""Reproduce exact-time research overlay using explicitly sourced local exports."""
import argparse,csv,hashlib,json
from datetime import datetime,timedelta,timezone
from pathlib import Path
from zoneinfo import ZoneInfo
from ict_smc_quant.contracts import MarketBar
from ict_smc_quant.feed_crosscheck import compare_feeds
from ict_smc_quant.replay import _bundled_rows
UTC=timezone.utc;ASOF=datetime.now(UTC)  # retrospective analysis time, never a historical receipt claim
FX=("EURUSD","GBPUSD","USDJPY","USDCHF","AUDUSD","NZDUSD","USDCAD")
def import_rows(rows,symbol,venue,zone=None):
    unique={};conflicts=set();repeats=0
    for r in rows:
        if isinstance(r,list):
            t=datetime.fromtimestamp(int(r[0])/1000,UTC);o,h,l,c,v=map(float,r[1:6])
        elif "t" in r:
            t=datetime.fromtimestamp(int(r["t"])/1000,UTC);o,h,l,c=map(float,(r["o"],r["h"],r["l"],r["c"]));v=float(r["v"] or 0)
        elif "time" in r:
            t=datetime.fromisoformat(r["time"]);o,h,l,c,v=map(float,(r["open"],r["high"],r["low"],r["close"],r["volume"]))
        else:
            t=datetime.fromisoformat(r["datetime"]).replace(tzinfo=ZoneInfo(zone)).astimezone(UTC)
            o,h,l,c=map(float,(r["open"],r["high"],r["low"],r["close"]));v=0
        fields=(o,h,l,c,v)
        if t in unique:
            repeats+=1
            if unique[t]!=fields:conflicts.add(t)
        unique[t]=fields
    bars=[MarketBar(symbol,venue,"15m",t,ASOF,*vals,volume_type="exchange_traded" if venue in ("binance","bybit","binance_repeat") else "unknown") for t,vals in sorted(unique.items()) if t not in conflicts]
    return bars,{"raw_count":len(rows),"duplicate_rows":repeats,"conflicting_duplicate_timestamps":len(conflicts),
                 "sha256":hashlib.sha256(json.dumps(rows,sort_keys=True,separators=(",",":")).encode()).hexdigest()}
def main():
    p=argparse.ArgumentParser();p.add_argument("--folder",type=Path,required=True);p.add_argument("--output",type=Path,required=True);a=p.parse_args()
    result=[]
    for sym in (*FX,"XAUUSD","BTCUSDT","ETHUSDT","XRPUSDT"):
        primary="binance" if sym.endswith("USDT") else "tickerlayer";market="linear_perpetual" if sym.endswith("USDT") else "spot_gold" if sym=="XAUUSD" else "spot_fx"
        def raw(provider):return json.loads((a.folder/f"cross-{sym}-{provider}.json").read_text())
        left,lmeta=import_rows(raw(primary),sym,primary)
        if primary=="binance":
            sources=[("bybit",raw("bybit"),None,True)]
            if sym=="BTCUSDT":sources.append(("binance_repeat", [r for r in _bundled_rows() if left[0].timestamp<=datetime.fromtimestamp(int(r[0])/1000,UTC)<=left[-1].timestamp],None,True))
        else:
            sources=[]
            if sym in FX:sources.append(("sifting",raw("sifting")+raw("sifting-tail1")+raw("sifting-tail2"),None,True))
            if sym in ("XAUUSD","EURUSD"):
                mp=a.folder/f"cross-{sym}-massive.txt"
                if mp.exists():
                    massive=[row for row in csv.DictReader(mp.open()) if str(row.get("t","")).isdigit()]
                    if massive and set(("t","o","h","l","c","v"))<=set(massive[0]):
                        sources.append(("massive",massive,None,True))
                td=list(csv.DictReader((a.folder/f"cross-{sym}-twelve.txt").open(),delimiter=";"))
                # Connector strips timezone metadata. Documented vendor default Sydney is tested as
                # a hypothesis; UTC interpretation is a separate diagnostic, not an inferred correction.
                sources.extend([("twelve_sydney_hypothesis",td,"Australia/Sydney",False),("twelve_utc_hypothesis",td,"UTC",False)])
        for name,rows,zone,verified in sources:
            right,rmeta=import_rows(rows,sym,primary if name=="binance_repeat" else name,zone)
            right=[b for b in right if left[0].timestamp<=b.timestamp<=left[-1].timestamp]
            if not right:continue
            r=compare_feeds(left,right,as_of=ASOF,primary_market=market,reference_market=market,
                tolerance_bps=3 if market=="spot_fx" else 10,timestamp_verified=verified)
            r.update(primary_metadata=lmeta,reference_metadata=rmeta,reference_label=name)
            result.append(r);print(sym,name,r["matched"],r["ohlc"]["close"]["median_abs_bps"],r["return_correlation"],r["within_tolerance"],r["review"])
    a.output.write_text(json.dumps(result,indent=2,allow_nan=False))
if __name__=="__main__":main()
