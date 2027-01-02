"""Train and compare existing MLP feature sets on explicit research exports."""
import argparse,json
from pathlib import Path
from datetime import datetime,timezone
from ict_smc_quant.ml_catalogue import session_feature_ablation
from ict_smc_quant.hardware_profile import budget,detect
from ict_smc_quant.replay import _bundled_rows
from ict_smc_quant.historical_data import parse_binance_usdm_klines
from strategy_session_matrix import load,SYM,START,END
def main():
    p=argparse.ArgumentParser();p.add_argument("--folder",type=Path,required=True);p.add_argument("--output",type=Path,required=True);a=p.parse_args()
    utc=timezone.utc;validation=datetime(2026,11,8,tzinfo=utc);holdout=datetime(2026,11,16,tzinfo=utc)
    results=[]
    for sym in ("BTCUSDT",*SYM):
        try:
            resource=budget(detect(a.output.parent))
            if not resource["training_allowed"]:
                results.append({"instrument":sym,"status":"deferred_resource_limits","resources":resource,"execution_authorized":False})
                continue
            if sym=="BTCUSDT":
                data=parse_binance_usdm_klines(_bundled_rows(),symbol=sym,interval="15m",retrieved_at=datetime(2026,12,26,0,0,2,tzinfo=utc),require_contiguous=True)
                bars=[x for x in data.bars if START<=x.timestamp<END];sha=data.content_sha256
            else:bars,sha=load(a.folder,sym)
            r=session_feature_ablation(bars,start=START,validation=validation,holdout=holdout,end=END,resources=resource,crypto=sym.endswith("USDT"))
            r.update(instrument=sym,source_sha256=sha);results.append(r)
            print(sym,r["status"],r.get("counts"),{k:(round(v["test_brier"],4),v["test_selected"]) for k,v in r.get("variants",{}).items()},flush=True)
        except Exception as exc:results.append({"instrument":sym,"status":"error","error":str(exc)});print(sym,"error",exc,flush=True)
    a.output.write_text(json.dumps({"version":"session-indicator-ablation-v1","results":results,"promotion_allowed":False,"execution_authorized":False},indent=2,allow_nan=False)+"\n")
if __name__=="__main__": main()
