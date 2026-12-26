"""Advisory point-in-time market context; no broker or order interface."""
from dataclasses import dataclass
from datetime import datetime
from math import isfinite
from statistics import mean

def value_area(counts, fraction=0.7):
    """Contiguous expansion from POC, ties toward lower bin."""
    x=tuple(counts)
    if not x or not 0<fraction<=1 or any(not isfinite(v) or v<0 for v in x) or sum(x)<=0:
        raise ValueError("invalid profile")
    p=max(range(len(x)),key=x.__getitem__)
    lo=hi=p
    acc=x[p]
    while acc < fraction*sum(x) and (lo>0 or hi<len(x)-1):
        if lo>0 and (hi==len(x)-1 or x[lo-1]>=x[hi+1]):
            lo-=1
            acc+=x[lo]
        else:
            hi+=1
            acc+=x[hi]
    return p,lo,hi

def tpo_profile(period_ranges, tick_size, *, max_bins=10000):
    """One count per price tick touched by each completed time bracket.
    Range-based approximation, not proof of actual traded prices."""
    if not isfinite(tick_size) or tick_size<=0 or not 1<=max_bins<=100000:
        raise ValueError("invalid grid")
    ranges=[]
    for low,high in period_ranges:
        if not all(isfinite(v) and v>0 for v in (low,high)) or low>high:
            raise ValueError("invalid range")
        a,b=round(low/tick_size),round(high/tick_size)
        if abs(low/tick_size-a)>1e-6 or abs(high/tick_size-b)>1e-6:
            raise ValueError("off grid")
        ranges.append((a,b))
    if not ranges:
        raise ValueError("empty brackets")
    start=min(a for a,b in ranges)
    size=max(b for a,b in ranges)-start+1
    if size>max_bins:
        raise ValueError("profile too wide")
    diff=[0]*(size+1)
    for a,b in ranges:
        diff[a-start]+=1
        diff[b-start+1]-=1
    counts=[]
    total=0
    for d in diff[:-1]:
        total+=d
        counts.append(total)
    p,l,h=value_area(counts)
    return {"poc_tick":start+p,"val_tick":start+l,"vah_tick":start+h,
            "tick_size":tick_size,"kind":"range_tpo_proxy"}

def book_imbalance(bids, asks, *, levels=5):
    """Snapshot depth imbalance; not executed order flow or spoofing proof."""
    if not isinstance(levels,int) or levels<1:
        raise ValueError("invalid levels")
    def side(rows,reverse):
        x=list(rows)
        if not x or any(not isfinite(p) or not isfinite(q) or p<=0 or q<=0 for p,q in x):
            raise ValueError("invalid depth")
        if len({p for p,q in x})!=len(x):
            raise ValueError("duplicate price levels")
        return sorted(x,reverse=reverse)[:levels]
    b,a=side(bids,True),side(asks,False)
    if b[0][0]>=a[0][0]:
        raise ValueError("crossed or locked book")
    bv,av=sum(q for p,q in b),sum(q for p,q in a)
    return (bv-av)/(bv+av)

@dataclass(frozen=True)
class MacroRelease:
    series: str
    unit: str
    actual: float
    consensus: float
    consensus_at: datetime
    released_at: datetime
    received_at: datetime
    source: str

    def surprise(self, issued_at):
        times=(self.consensus_at,self.released_at,self.received_at,issued_at)
        if any(t.utcoffset() is None for t in times) or not self.consensus_at<self.released_at<=self.received_at<=issued_at:
            raise ValueError("unavailable release or invalid vintage")
        if not all(s.strip() for s in (self.series,self.unit,self.source)) or not all(isfinite(v) for v in (self.actual,self.consensus)):
            raise ValueError("invalid release")
        return self.actual-self.consensus

def balance_of_power(bars, window=20):
    """Mean candle body/range; flat candles contribute zero."""
    if not isinstance(window,int) or window<1:
        raise ValueError("invalid window")
    x=list(bars)
    if len(x)<window:
        return None
    return mean((b.close-b.open)/(b.high-b.low) if b.high>b.low else 0.0 for b in x[-window:])
