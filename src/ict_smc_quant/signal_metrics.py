"""Shadow-only signal diagnostics; inputs must be aligned, matured OOS observations."""
from math import isfinite, sqrt, log, exp, fsum
from itertools import islice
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

def forecast_error_breadth(error_rows, *, max_columns=128):
    """Descriptive redundancy of matched, resolved forecast-error columns.

    Rows must already be time/target aligned by the caller. For N measurable
    equal-weight standardized columns use N/(1+(N-1)*mean(abs(rho_ij))).
    Absolute Pearson correlations conservatively treat inverse duplicates as
    redundant, not as independent bets. This is not an estimate of portfolio
    Sharpe, genuine independent alpha, or a confidence interval. Constant
    errors are not evidence of independence. No missing-value imputation.
    """
    if type(max_columns) is not int or not 1<=max_columns<=192:
        raise ValueError("invalid offline breadth column bound")
    rows=[]
    try:
        for raw in islice(error_rows,513):
            row=tuple(islice(raw,max_columns+1))
            if (not 1<=len(row)<=max_columns or rows and len(row)!=len(rows[0])
                or any(type(v) not in (int,float) or abs(v)>2e6 or not isfinite(v) for v in row)):
                raise ValueError("invalid bounded aligned error matrix")
            rows.append(row)
    except (TypeError,OverflowError) as exc:
        raise ValueError("invalid aligned error matrix") from exc
    if not rows or len(rows)>512:
        raise ValueError("bounded aligned error observations required")
    count=len(rows[0])
    base=dict(method="absolute-pearson-error-breadth-v1",observations=len(rows),models=count,
        effective_error_breadth=None,measurable_breadth=None,mean_absolute_correlation=None,
        measurable_models=None,unmeasurable_columns=None,independence_established=False,
        execution_authorized=False,promotion_allowed=False)
    if len(rows)<30:
        return dict(base,status="insufficient_aligned_samples")
    unit=[];constant=[]
    for i,col in enumerate(zip(*rows)):
        # Normalizing first keeps variance calculation numerically bounded.
        scale=max(abs(v) for v in col)
        scaled=[v/scale for v in col] if scale else [0.]*len(col)
        center=fsum(scaled)/len(scaled)
        centered=[v-center for v in scaled]
        norm=sqrt(fsum(v*v for v in centered))
        if norm<=1e-12*sqrt(len(col)):
            constant.append(i)
        else:
            unit.append([v/norm for v in centered])
    n=len(unit)
    if n==0:
        mean_absolute=None;measurable=None
    elif n==1:
        mean_absolute=None;measurable=1.0
    else:
        total=fsum(min(1.,abs(fsum(x*y for x,y in zip(a,b))))
                  for i,a in enumerate(unit) for b in unit[:i])
        mean_absolute=total/(n*(n-1)/2)
        measurable=n/(1+(n-1)*mean_absolute)
    return dict(base,status="constant_error_stream" if constant else "measured_redundancy",
        measurable_models=n,unmeasurable_columns=constant,measurable_breadth=measurable,
        mean_absolute_correlation=mean_absolute,
        effective_error_breadth=None if constant else measurable)
