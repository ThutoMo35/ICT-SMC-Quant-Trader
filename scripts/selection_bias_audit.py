"""Re-run the previously observed BTC 2022 H2 trial paths for a selection audit."""
import argparse,json
from collections import defaultdict
from datetime import datetime,timezone,timedelta
from math import expm1
from pathlib import Path
from protected_horizon_validation import load
from ict_smc_quant.weekday_strategy import evaluate_period, ALL_RULES
from ict_smc_quant.validation import selection_bias_report

START=datetime(2022,7,1,tzinfo=timezone.utc);END=datetime(2023,1,1,tzinfo=timezone.utc)
def run(folder):
    bars,funding,sources=load(folder,"BTCUSDT",START,END,interval="15m")
    records=evaluate_period(bars,funding,start=START,end=END)
    paths={};counts={}
    for rule in ALL_RULES:
        daily=defaultdict(float);r=records[(rule,"ALL")]
        for x in r:daily[x["at"].date()]+=x["log_account_proxy"]["20"]
        paths[rule]=[expm1(daily[(START+timedelta(days=i)).date()]) for i in range((END-START).days)]
        counts[rule]=len(r)
    return dict(symbol="BTCUSDT",venue="BINANCE_FUTURES_USDM",bars=len(bars),funding_events=len(funding),
        period=[START.isoformat(),END.isoformat()],sources=sources,trade_counts=counts,
        cost_bps=20,report=selection_bias_report(paths,blocks=8),prior_viewed_development=True,
        limitations="Aligned closed-risk-capped simple proxy daily returns, all 18 predeclared unrestricted paths; actual archived funding stress, not actual NAV; no untouched holdout",
        execution_authorized=False,promotion_allowed=False)
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("folder",type=Path);p.add_argument("output",type=Path);a=p.parse_args()
    a.output.write_text(json.dumps(run(a.folder),separators=(",",":"),allow_nan=False)+"\n")
