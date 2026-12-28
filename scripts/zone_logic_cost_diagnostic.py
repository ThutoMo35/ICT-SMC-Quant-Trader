"""Post-experiment diagnostics; same frozen episodes, no parameter changes."""
from scripts.zone_logic_validation import START,END,SYMBOL
from scripts.protected_horizon_validation import load
from ict_smc_quant.zone_logic_replay import replay_zone_logic
from statistics import median,mean
from math import expm1,log1p
from pathlib import Path
import argparse,json
def run(root):
    bars,funding,sources=load(root,SYMBOL,START,END,"15m")
    rows,counts=replay_zone_logic(bars,funding)
    risk=[10000*abs(r["entry"]-r["stop"])/r["entry"] for r in rows]
    gross=[r["exposure"]*r["gross_unit_return"] for r in rows]
    loss=[-v for v in gross if v<0];wins=[v for v in gross if v>0]
    return dict(episodes=len(rows),median_initial_risk_bps=median(risk),risk_under_20bps=sum(v<20 for v in risk),
        median_round_trip_20bps_as_initial_r=median(20/v for v in risk),
        gross_closed_proxy_return=expm1(sum(log1p(v) for v in gross)),gross_profit_factor=sum(wins)/sum(loss),
        gross_win_rate=len(wins)/len(gross),mean_gross_account_return=mean(gross),counts=counts,
        sources=sources,scope="Post-hoc diagnostic on same frozen episodes; no altered parameters or evaluation selection.",
        execution_authorized=False,promotion_allowed=False)
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("root",type=Path);p.add_argument("output",type=Path);a=p.parse_args()
    with a.output.open("x") as f:json.dump(run(a.root),f,indent=2,allow_nan=False)
