"""Shadow-only signal diagnostics; inputs must be aligned, matured OOS observations."""
from math import isfinite, sqrt, log, exp
from statistics import mean, stdev

def _values(xs):
    xs=list(xs)
    if not xs or not all(isfinite(x) for x in xs):
        raise ValueError("empty or nonfinite observations")
    return xs

def _ranks(xs):
    order=sorted(range(len(xs)),key=xs.__getitem__)
    out=[0.]*len(xs)
    i=0
    while i<len(xs):
        j=i+1
        while j<len(xs) and xs[order[j]]==xs[order[i]]:
            j+=1
        for k in order[i:j]:
            out[k]=(i+j-1)/2
        i=j
    return out

def information_coefficient(signals, returns, *, rank=True):
    x,y=_values(signals),_values(returns)
    if len(x)!=len(y) or len(x)<3:
        raise ValueError("insufficient aligned observations")
    if rank:
        x,y=_ranks(x),_ranks(y)
    a,b=mean(x),mean(y)
    dx,dy=[v-a for v in x],[v-b for v in y]
    den=sqrt(sum(v*v for v in dx)*sum(v*v for v in dy))
    return sum(u*v for u,v in zip(dx,dy))/den if den else None

def ic_stability(period_ics):
    x=_values(period_ics)
    if len(x)<2 or any(abs(v)>1.00000001 for v in x):
        raise ValueError("invalid period ICs")
    s=stdev(x)
    return mean(x)/s if s else None

def fundamental_law(ic, effective_breadth, transfer_coefficient=1.):
    if not all(isfinite(v) for v in (ic,effective_breadth,transfer_coefficient)) or abs(ic)>1 or effective_breadth<0 or not 0<=transfer_coefficient<=1:
        raise ValueError("invalid assumptions")
    return ic*sqrt(effective_breadth)*transfer_coefficient

def signal_half_life(horizon_ics):
    """Log-linear decay fit, same-sign nonzero ICs only; horizon units supplied by caller."""
    rows=list(horizon_ics)
    if len(rows)<3 or any(not isfinite(h) or not isfinite(v) or h<0 or not 0<abs(v)<=1 for h,v in rows) or any(a[0]>=b[0] for a,b in zip(rows,rows[1:])):
        raise ValueError("invalid horizon curve")
    if any(v*rows[0][1]<=0 for h,v in rows):
        return None
    x=[h for h,v in rows]; y=[log(abs(v)) for h,v in rows]
    a,b=mean(x),mean(y)
    slope=sum((h-a)*(v-b) for h,v in zip(x,y))/sum((h-a)**2 for h in x)
    return -log(2)/slope if slope<0 else None

def turnover(previous, current, cost_bps=0.):
    """Weights include cash for conventional one-way turnover; cost per traded notional."""
    if not isfinite(cost_bps) or cost_bps<0 or not all(isfinite(v) for v in list(previous.values())+list(current.values())):
        raise ValueError("invalid weights or cost")
    traded=sum(abs(current.get(k,0.)-previous.get(k,0.)) for k in previous.keys()|current.keys())
    return {"one_way_turnover":traded/2,"gross_weight_change":traded,
            "cost_fraction":traded*cost_bps/10000}

def quantile_spread(signals, returns, bins=5):
    x,y=_values(signals),_values(returns)
    if len(x)!=len(y) or not isinstance(bins,int) or bins<2 or len(x)<bins*2:
        raise ValueError("insufficient aligned observations")
    order=sorted(range(len(x)),key=x.__getitem__)
    groups=[order[i*len(x)//bins:(i+1)*len(x)//bins] for i in range(bins)]
    if any(x[a[-1]]==x[b[0]] for a,b in zip(groups,groups[1:])):
        return None
    means=[mean(y[j] for j in g) for g in groups]
    return {"means":means,"spread":means[-1]-means[0],
            "monotonic":all(a<=b for a,b in zip(means,means[1:])),
            "counts":[len(g) for g in groups],"execution_authorized":False}
