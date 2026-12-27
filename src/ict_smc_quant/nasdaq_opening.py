"""Shadow-only Nasdaq opening research; no broker authority."""
from dataclasses import dataclass
from datetime import datetime, timedelta, time
from zoneinfo import ZoneInfo
from math import isfinite

WATCHLIST = ("AAPL","MSFT","NVDA","GOOG","GOOGL","AMZN","AVGO","META","TSLA","AMD","MU")
NY = ZoneInfo("America/New_York")
CAT = ZoneInfo("Africa/Gaborone")

@dataclass(frozen=True)
class Constituent:
    ticker: str
    weight: float
    return_fraction: float
    available_at: datetime

def rank_constituents(rows, as_of, max_age=timedelta(minutes=5)):
    rows=list(rows)
    if as_of.utcoffset() is None or max_age<=timedelta(0):
        raise ValueError("invalid clock")
    if not rows or len({r.ticker for r in rows})!=len(rows):
        raise ValueError("empty or duplicate constituent")
    if any(r.available_at.utcoffset() is None or not timedelta(0)<=as_of-r.available_at<=max_age
           or not isfinite(r.weight) or not 0<r.weight<=1
           or not isfinite(r.return_fraction) or r.return_fraction<=-1 for r in rows):
        raise ValueError("invalid or stale constituent")
    coverage=sum(r.weight for r in rows)
    if coverage>1.000001:
        raise ValueError("invalid total weight")
    groups={}
    for r in rows:
        k="ALPHABET" if r.ticker in ("GOOG","GOOGL") else r.ticker
        w,c=groups.get(k,(0.,0.))
        groups[k]=(w+r.weight,c+r.weight*r.return_fraction)
    ranked=sorted([(k,c/w,c) for k,(w,c) in groups.items()],key=lambda x:(-x[1],x[0]))
    return {"ranked":ranked,"coverage":coverage,
            "weighted_return":sum(c for w,c in groups.values())/coverage,
            "positive_weight_fraction":sum(w for w,c in groups.values() if c>0)/coverage}

def opening_review(as_of, session_open, session_close, rows, *,
                   technical_direction, retest_confirmed, news_clear,
                   min_coverage=.35, breadth=.7):
    """Caller must supply verified exchange calendar and point-in-time inputs."""
    result={"status":"abstain","execution_authorized":False}
    if any(t.utcoffset() is None for t in (as_of,session_open,session_close)):
        raise ValueError("naive clock")
    local=session_open.astimezone(NY)
    if local.weekday()>=5 or local.time()!=time(9,30) or session_close<=session_open:
        raise ValueError("invalid session")
    if not session_open+timedelta(minutes=15)<=as_of<min(session_open+timedelta(hours=1),session_close):
        return result
    metrics=rank_constituents(rows,as_of)
    result.update(metrics)
    if not news_clear or not retest_confirmed or metrics["coverage"]<min_coverage:
        return result
    p=metrics["positive_weight_fraction"]
    r=metrics["weighted_return"]
    if (technical_direction==1 and p>=breadth and r>0) or (technical_direction==-1 and p<=1-breadth and r<0):
        result["status"]="shadow_review"
    return result
