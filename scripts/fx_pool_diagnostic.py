"""Predeclared indicative-rate forecast comparison; not executable FX PnL."""
from bisect import bisect_left,bisect_right
from csv import DictReader
from datetime import datetime,timedelta,timezone
from hashlib import sha256
from pathlib import Path
import argparse,json
from ict_smc_quant.mirror_descent import ResolvedForecastRound,model_pool_review

SOURCE="https://fred.stlouisfed.org/graph/fredgraph.csv?id=DEXUSEU&cosd=1999-01-01&coed=2024-12-31"
UTC=timezone.utc
LAGS=tuple(range(1,13))
SCALES=(.25,.5,1.,1.5,2.)
DIRECTIONS=(-1,1)
DELAY=timedelta(days=14)

def run(raw):
    rows=[];last=None
    for row in DictReader(raw.decode("utf-8-sig").splitlines()):
        t=datetime.fromisoformat(row.get("observation_date",row.get("DATE"))).replace(tzinfo=UTC)
        if last is not None and t<=last:raise ValueError("nonchronological observations")
        last=t
        if row["DEXUSEU"] in (".",""):continue
        p=float(row["DEXUSEU"])
        if not 0<p<10:raise ValueError("invalid exchange rate")
        rows.append((t,p))
    dates=[r[0] for r in rows]
    def predictions(i):
        # All variants use only observations assumed available at anchor+14 days.
        # 120 rule variants, not independently trained neural networks.
        return tuple((f"lag{lag:02}-sign{d:+}-scale{s:g}","fx-proxy-v1",
             d*s*10000*(rows[i][1]/rows[i-lag][1]-1))
             for lag in LAGS for d in DIRECTIONS for s in SCALES)
    rounds=[]
    for i in range(12,len(rows)):
        issue=dates[i]+DELAY
        if rounds and issue<rounds[-1].outcome_available_at:continue
        start=bisect_right(dates,issue)
        end=bisect_left(dates,issue+timedelta(days=7))
        if end>=len(rows) or start>=end:continue
        y=10000*(rows[end][1]/rows[start][1]-1)
        rounds.append(ResolvedForecastRound("EURUSD","FRED_INDICATIVE","buy",1,issue,dates[end]+DELAY,predictions(i),y))
    # Last current input after all resolved historical rows; no trade instruction.
    at=dates[-1]+DELAY+timedelta(days=1)
    history=[r for r in rounds if r.outcome_available_at<at][-512:]
    result=model_pool_review(history,predictions(len(rows)-1),instrument="EURUSD",venue="FRED_INDICATIVE",
                            side="buy",horizon_bars=1,as_of=at)
    return dict(source=SOURCE,sha256=sha256(raw).hexdigest(),observations=len(rows),
                first_observed=dates[0].isoformat(),last_observed=dates[-1].isoformat(),
                assumed_release_lag_days=14,first_issued=history[0].issued_at.isoformat(),
                last_resolved=history[-1].outcome_available_at.isoformat(),
                result=result,interpretation="Indicative published FX rate changes; assumed delay, not vintage-verified publication times, bid/ask, returns from executable orders, actual neural nets, or evidence of profit.")

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("csv",type=Path);p.add_argument("out",type=Path);a=p.parse_args()
    result=run(a.csv.read_bytes());result["protocol_sha256"]=sha256(Path(__file__).read_bytes()).hexdigest()
    a.out.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
