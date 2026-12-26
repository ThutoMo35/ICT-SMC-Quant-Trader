"""Versioned research features; no trade authorization."""
from math import isfinite, floor
from statistics import mean
from collections import defaultdict

EMA_PERIODS = (5,10,20,50,100,200)
FEATURE_VERSION = "quant-evidence-v1"

def ema_features(bars, issued_at):
    """SMA-seeded causal EMA, unavailable until sufficient warmup."""
    data = list(bars)
    if issued_at.utcoffset() is None:
        raise ValueError("timezone required")
    if not data or len({(b.instrument,b.venue,b.timeframe) for b in data}) != 1:
        raise ValueError("one nonempty series required")
    if any(not b.is_closed or b.received_at > issued_at or b.close <= 0 for b in data):
        raise ValueError("unavailable or invalid bar")
    if any(a.timestamp >= b.timestamp for a,b in zip(data,data[1:])):
        raise ValueError("chronology required")
    result = {}
    for n in EMA_PERIODS:
        if len(data)<n:
            result[n]=None
            continue
        v=mean(b.close for b in data[:n])
        for b in data[n:]:
            v += 2/(n+1)*(b.close-v)
        result[n]=v
    return result

def volume_profile(trades, tick_size, *, volume_kind):
    """Aggregate actual traded quantity at integer tick bins; not OHLC estimates."""
    if volume_kind != "exchange_traded":
        raise ValueError("actual traded volume required")
    if not isfinite(tick_size) or tick_size<=0:
        raise ValueError("positive tick size required")
    bins=defaultdict(float)
    for price,qty in trades:
        if not all(isfinite(x) and x>0 for x in (price,qty)):
            raise ValueError("invalid trade")
        index=round(price/tick_size)
        if abs(price/tick_size-index)>1e-6:
            raise ValueError("off-grid trade")
        bins[index]+=qty
    if not bins:
        raise ValueError("empty trades")
    poc=min(bins,key=lambda k:(-bins[k],k))
    threshold=mean(bins.values())
    return {"bins":tuple(sorted(bins.items())), "poc_tick":poc,
            "hvn_ticks":tuple(sorted(k for k,v in bins.items() if v>threshold)),
            "tick_size":tick_size, "hvn_method":"above_mean_occupied_bin"}

def mean_reversion_fit(values):
    """AR(1) equilibrium diagnostic; not proof of stationarity."""
    x=list(values)
    if len(x)<20 or any(not isfinite(v) for v in x):
        raise ValueError("20 finite observations required")
    a,b=x[:-1],x[1:]
    ma,mb=mean(a),mean(b)
    den=sum((v-ma)**2 for v in a)
    if den==0:
        return {"phi":None,"equilibrium":None,"status":"constant" if min(x)==max(x) else "unidentifiable_fit"}
    phi=sum((u-ma)*(v-mb) for u,v in zip(a,b))/den
    return {"phi":phi,"equilibrium":(mb-phi*ma)/(1-phi) if abs(phi)<1 else None,
            "status":"stationarity_unverified" if abs(phi)<1 else "non_reverting_fit"}
