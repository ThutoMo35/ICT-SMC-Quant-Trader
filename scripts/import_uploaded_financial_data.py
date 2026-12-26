"""Stage uploaded research data without inventing timestamps or instrument identities."""
import argparse, csv, hashlib, json, math, sqlite3
from pathlib import Path

def observations(path):
    with path.open(newline="",encoding="utf-8-sig") as stream:
        for row in csv.DictReader(stream):
            r={k.lower():v for k,v in row.items()}
            if "date_time" in r:
                yield r["date_time"],path.name.split("-")[0],"15m",r
            elif "clock" in r:
                for symbol in ("eurusd","audusd","eurgbp","gbpusd","nzdusd","usdchf","usdjpy"):
                    yield r["date"]+" "+r["clock"],symbol.upper(),"1h",{k:r[k+"_"+symbol] for k in ("open","high","low","close","tikvol")}
            elif "symbol" in r:
                yield r["date"],r["symbol"],"1d",r
            elif "gld" in r:
                for symbol in ("spx","gld","uso","slv","eur/usd"):
                    yield r["date"],symbol.upper(),"daily_close",{"close":r[symbol]}
            else:
                yield r["date"],"UNVERIFIED_GOLD_SERIES","1d",r

def stage(folder, database):
    with sqlite3.connect(database) as db:
        db.execute("CREATE TABLE IF NOT EXISTS staging (digest TEXT, source TEXT, timestamp_raw TEXT, symbol TEXT, timeframe TEXT, payload TEXT, status TEXT, PRIMARY KEY(digest,timestamp_raw,symbol,timeframe))")
        for path in sorted(Path(folder).glob("*.csv")):
            with path.open("rb") as f: digest=hashlib.file_digest(f,"sha256").hexdigest()
            counts={"staged":0,"quarantined":0}
            def records():
                for t,s,tf,r in observations(path):
                    status="metadata_pending"
                    try:
                        c=float(r["close"])
                        if not math.isfinite(c) or c<=0: raise ValueError()
                        if tf!="daily_close":
                            o,h,l=[float(r[k]) for k in ("open","high","low")]
                            if not all(map(math.isfinite,(o,h,l))) or not 0<l<=min(o,c)<=max(o,c)<=h: raise ValueError()
                    except (ValueError,TypeError,KeyError):
                        status="quarantined"
                    counts["quarantined" if status=="quarantined" else "staged"]+=1
                    yield digest,path.name,t,s,tf,json.dumps(r,sort_keys=True),status
            db.executemany("INSERT OR IGNORE INTO staging VALUES (?,?,?,?,?,?,?)",records())
            print(path.name,counts)
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("folder");p.add_argument("database");a=p.parse_args();stage(a.folder,a.database)
