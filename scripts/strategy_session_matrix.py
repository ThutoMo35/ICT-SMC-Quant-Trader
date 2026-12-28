"""Run the frozen strategy/session matrix on canonical provider exports.
Pass a folder with ict-session-SYMBOL.jsonl files (TickerLayer or Binance arrays).
No order routing or external network in this script.
"""
import argparse,json,hashlib
from pathlib import Path
from datetime import datetime,timedelta,timezone
from ict_smc_quant.contracts import MarketBar
from ict_smc_quant.replay import _bundled_rows
from ict_smc_quant.historical_data import parse_binance_usdm_klines
from ict_smc_quant.session_matrix import evaluate_session_matrix,STRATEGIES
UTC=timezone.utc;STEP=timedelta(minutes=15)
START=datetime(2026,10,1,tzinfo=UTC);SPLIT=datetime(2026,11,16,tzinfo=UTC);END=datetime(2026,12,25,tzinfo=UTC)
SYM=("EURUSD","GBPUSD","USDJPY","USDCHF","AUDUSD","NZDUSD","USDCAD","XAUUSD","ETHUSDT","XRPUSDT")
def load(root,symbol):
    path=root/f"ict-session-{symbol}.jsonl";raw=path.read_bytes();rows=[json.loads(l) for l in raw.splitlines()]
    bars=[]
    for x in rows:
        if isinstance(x,list):
            t=datetime.fromtimestamp(int(x[0])/1000,UTC);o,h,l,c,v=map(float,x[1:6]);venue="BINANCE_FUTURES_USDM";vt="exchange_traded"
        else:
            t=datetime.fromtimestamp(int(x["t"])/1000,UTC);o,h,l,c=map(float,(x["o"],x["h"],x["l"],x["c"]));v=float(x["v"] or 0)
            venue="TICKERLAYER_COMMODITIES" if symbol=="XAUUSD" else "TICKERLAYER_FX";vt="unknown"
        if START<=t<END:bars.append(MarketBar(symbol,venue,"15m",t,t+STEP+timedelta(seconds=1),o,h,l,c,v,volume_type=vt))
    return sorted(bars,key=lambda x:x.timestamp),hashlib.sha256(raw).hexdigest()
def main():
    p=argparse.ArgumentParser();p.add_argument("--folder",type=Path,required=True);p.add_argument("--output",type=Path,required=True);a=p.parse_args()
    reports=[];errors=[]
    raw=_bundled_rows();b=parse_binance_usdm_klines(raw,symbol="BTCUSDT",interval="15m",retrieved_at=datetime(2026,12,26,0,0,2,tzinfo=UTC),require_contiguous=True)
    btc=[x for x in b.bars if START<=x.timestamp<END]
    r=evaluate_session_matrix(btc,start=START,split=SPLIT,end=END,crypto=True);r["source_sha256"]=b.content_sha256;reports.append(r)
    print("BTCUSDT",r["rows"],len(r["cells"]),flush=True)
    for symbol in SYM:
        try:
            bars,sha=load(a.folder,symbol);r=evaluate_session_matrix(bars,start=START,split=SPLIT,end=END,crypto=symbol.endswith("USDT"));r["source_sha256"]=sha;reports.append(r)
            print(symbol,r["rows"],r["segments"],len(r["cells"]),flush=True)
        except Exception as e:errors.append({"symbol":symbol,"error":type(e).__name__,"detail":str(e)});print(symbol,"ERROR",str(e),flush=True)
    out={"version":"strategy-session-matrix-v1","assets":reports,"errors":errors,"strategies":list(STRATEGIES),
         "not_tested":["complete AMD","BTMM","Turtle Soup as distinct rule","order flow","momentum pinball","grid","arbitrage","options volatility","macro carry","statistical pairs","standalone price action","H4 CRT sequence","trend/mean reversion family other than implemented proxies"],
         "holdout_rule":"Oct 1–Nov 15 discovery; Nov 16–Dec 24 later holdout; one day embargo on each side. 6/12bp costs, fixed 2nd-next-open and four bar close, nonoverlap per strategy, gap segmented. Session and killzone entry cannot switch from decision; exit remains in same session. No portfolio sizing, actual fees, broker holidays, funding or order routing.",
         "promotion_allowed":False,"execution_authorized":False}
    a.output.write_text(json.dumps(out,indent=2,allow_nan=False)+"\n")
if __name__=="__main__":main()
