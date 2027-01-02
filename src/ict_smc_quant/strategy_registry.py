"""Research registry; registration does not authorize execution."""
from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo
from math import isfinite, log
from statistics import mean, pstdev
from functools import lru_cache
from copy import deepcopy

FAMILIES = {
 "ict_smc": ("ohlcv", "structure"),
 "orb": ("ohlcv", "session_range"),
 "crt": ("ohlcv", "range_reclaim"),
 "amd": ("ohlcv", "range_cycle"),
 "turtle_soup": ("ohlcv", "range_reclaim"),
 "order_flow": ("trades_and_book", "flow"),
 "btmm": ("ohlcv", "range_cycle"),
 "price_action": ("ohlcv", "structure"),
 "momentum": ("ohlcv", "momentum"),
 "momentum_pinball": ("daily_and_intraday", "session_range"),
 "grid": ("quotes_and_inventory", "grid"),
 "arbitrage": ("synchronized_executable_quotes", "spread"),
 "statistical": ("aligned_history", "statistics"),
 "least_squares": ("aligned_history", "regression"),
 "trend_following": ("ohlcv", "momentum"),
 "mean_reversion": ("ohlcv", "statistics"),
 "options_volatility": ("option_chain", "volatility"),
 "macro_carry": ("point_in_time_macro_and_rates", "carry"),
}
SESSIONS = {"london": ("Europe/London",8,0),
 "ny_equities": ("America/New_York",9,30),
 "crypto_utc": ("UTC",0,0),
 "research_utc": ("UTC",14,0)}

def session_window(day, session, user_zone="Africa/Gaborone", minutes=15):
    """day is exchange-local date; calendar eligibility must be checked separately."""
    if minutes <= 0: raise ValueError("invalid window")
    zone,h,m=SESSIONS[session]
    start=datetime(day.year,day.month,day.day,h,m,tzinfo=ZoneInfo(zone)).astimezone(timezone.utc)
    end=start+timedelta(minutes=minutes)
    user=ZoneInfo(user_zone)
    return dict(start_utc=start.isoformat(),end_utc=end.isoformat(),
                start_local=start.astimezone(user).isoformat(),end_local=end.astimezone(user).isoformat())

def localize_event(event,user_zone="Africa/Gaborone"):
    stamp=datetime.fromisoformat(event["available_at"])
    if stamp.tzinfo is None: raise ValueError("naive event time")
    return {**event,"display_time":stamp.astimezone(ZoneInfo(user_zone)).isoformat()}

def research_features(closes, lookback=20):
    """Trailing closed prices only; no trade decision."""
    if lookback<3 or len(closes)<lookback+1: return None
    x=list(closes[-lookback-1:])
    if not all(isfinite(v) and v>0 for v in x): raise ValueError("invalid prices")
    y=[log(v) for v in x[1:]]
    t=list(range(len(y))); tm=mean(t); ym=mean(y)
    slope=sum((a-tm)*(b-ym) for a,b in zip(t,y))/sum((a-tm)**2 for a in t)
    r=[log(b/a) for a,b in zip(x,x[1:])]
    sd=pstdev(x[1:])
    return dict(roc=x[-1]/x[0]-1,realized_volatility=pstdev(r),
                regression_slope=slope,zscore=(x[-1]-mean(x[1:]))/sd if sd else None)

def grid_levels(low,high,intervals,roundtrip_cost=0.0006):
    """Illustrative geometric chart levels only; no orders or inventory allocation."""
    if not all(isfinite(v) for v in (low,high,roundtrip_cost)) or not 0<low<high or not 1<=intervals<=1000 or roundtrip_cost<0:
        raise ValueError("invalid grid")
    ratio=(high/low)**(1/intervals)
    if ratio-1<=roundtrip_cost: raise ValueError("spacing does not clear assumed costs")
    return [low*ratio**i for i in range(intervals+1)]


@lru_cache(maxsize=1)
def _read_catalogue():
    from importlib.resources import files
    import json
    from hashlib import sha256
    root=files("ict_smc_quant").joinpath("resources")
    data=json.loads(root.joinpath("strategy_catalogue.json").read_text(encoding="utf-8"))
    entries=[]
    for n,part in enumerate(data["parts"],1):
        name=f"strategy_catalogue_part_{n:02}.json"
        if part["file"]!=name:raise ValueError("invalid catalogue part name")
        raw=root.joinpath(name).read_bytes()
        if sha256(raw).hexdigest()!=part["sha256"]:raise ValueError("catalogue part checksum mismatch")
        rows=json.loads(raw)
        if len(rows)!=part["count"]:raise ValueError("catalogue part count mismatch")
        entries.extend(rows)
    data["entries"]=entries
    if (data["schema"]!="supplied-strategy-catalogue-v2"
        or data["distinct_named_concepts"]!=len(entries)
        or data["source_rows"]!=sum(len(x["source_refs"]) for x in entries)
        or data["source_duplicate_rows"]!=data["source_rows"]-len(entries)
        or len({x["id"] for x in entries})!=len(entries)
        or any(x["execution_authorized"] is not False or x["promotion_allowed"] is not False for x in entries)):
        raise ValueError("invalid catalogue")
    return data


def catalogue_summary():
    """Versioned research knowledge overview, not a new executable strategy list."""
    from collections import Counter
    data=_read_catalogue()
    entries=data["entries"]
    return dict(schema=data["schema"],source_rows=data["source_rows"],unique_concepts=len(entries),
                source_duplicates=data["source_duplicate_rows"],definition_review=sum(bool(x.get("requires_definition_review")) for x in entries),maturity=dict(Counter(x["maturity"] for x in entries)),
                families=dict(Counter(x["family"] for x in entries)),components=len({x["component"] for x in entries}),
                promotion_allowed=False,execution_authorized=False)


def catalogue_index():
    """Bounded UI index, one row per distinct source concept."""
    return [{k:x[k] for k in ("id","name","family","role","component","maturity")} for x in _read_catalogue()["entries"]]


def catalogue_lookup(query, *, limit=50):
    if not isinstance(query,str) or not query.strip() or type(limit) is not int or not 1<=limit<=100:
        raise ValueError("invalid lookup")
    q=query.casefold().strip()
    return deepcopy([x for x in _read_catalogue()["entries"] if q in x["name"].casefold()
            or q in x["family"].casefold() or q in x["component"].casefold()][:limit])
