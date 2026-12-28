"""Research-only CLI, delegating to the shared exact scanner replay implementation."""
import argparse, csv, json
from datetime import datetime
from ict_smc_quant.replay import evaluate, run_exact_scanner as run

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("csv")
    p.add_argument("--symbol",default="BTCUSDT")
    p.add_argument("--cutoff",required=True)
    p.add_argument("--original",action="store_true")
    a=p.parse_args()
    with open(a.csv,newline="") as f:
        rows=list(csv.reader(f))[1:]
    print(json.dumps(run(rows,a.symbol,datetime.fromisoformat(a.cutoff),a.original),indent=2))
