"""Analyze explicitly exported Binance aggregate trades; no broker services."""
import argparse,json
from pathlib import Path
from decimal import Decimal
from datetime import datetime,timezone,timedelta
from ict_smc_quant.footprint import binance_aggregate_prints,footprint
def main():
 p=argparse.ArgumentParser();p.add_argument("file",type=Path);p.add_argument("--bin-size",required=True);a=p.parse_args()
 d=json.loads(a.file.read_text());dt=lambda ms:datetime.fromtimestamp(ms/1000,timezone.utc)
 rows=d["rows"];b=binance_aggregate_prints(rows,instrument=d["symbol"],received_at=dt(d["received"]))
 # The API end is inclusive milliseconds; footprint interval is half-open.
 r=footprint(b,start=dt(d["start"]),end=dt(d["end"])+timedelta(milliseconds=1),as_of=dt(d["received"]),
             bin_size=Decimal(a.bin_size),window_complete=len(rows)<d["limit"])
 import hashlib
 r["source_sha256"]=hashlib.sha256(a.file.read_bytes()).hexdigest()
 print(json.dumps(r,indent=2))
if __name__=="__main__":main()
