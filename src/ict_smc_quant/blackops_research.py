"""Independent shadow features; no execution authority or broker access."""
from math import exp, isfinite, sqrt
from statistics import mean, stdev

def orbital_proximity(price, zone, atr, scale=1.0):
    if not all(isfinite(x) and x > 0 for x in (price, zone, atr, scale)):
        raise ValueError("invalid proximity inputs")
    width = atr * scale
    if not isfinite(width) or width <= 0:
        raise ValueError("invalid width")
    d = abs(price-zone)/width
    return 0.0 if d > 38 else exp(-0.5*d*d)

def shadow_expectancy(probability, win_r, loss_r, cost_r, uncertainty_r):
    """Probability must be externally calibrated for the candidate and horizon."""
    values = (probability, win_r, loss_r, cost_r, uncertainty_r)
    if not all(isfinite(x) for x in values) or not 0 <= probability <= 1 or min(values[1:]) < 0 or min(win_r, loss_r) <= 0:
        raise ValueError("invalid expectancy inputs")
    edge = probability*win_r-(1-probability)*loss_r-cost_r-uncertainty_r
    return {"lower_edge_r":edge,"status":"shadow_review" if edge>0 else "abstain","execution_authorized":False}

def research_reward(net_return, drawdown, turnover, risk_penalty=2., turnover_penalty=0.001):
    values=(net_return,drawdown,turnover,risk_penalty,turnover_penalty)
    if not all(isfinite(x) for x in values) or min(values[1:])<0 or drawdown>1:
        raise ValueError("invalid reward inputs")
    return net_return-risk_penalty*drawdown-turnover_penalty*turnover

def differential_sharpe(returns, benchmark):
    """Unannualized sample Sharpe; aligned equal-duration observations required."""
    a,b=list(returns),list(benchmark)
    if len(a)!=len(b) or len(a)<2 or not all(isfinite(x) for x in a+b):
        raise ValueError("invalid aligned returns")
    d=[x-y for x,y in zip(a,b)]
    s=stdev(d)
    return mean(d)/s if s>0 else None

def path_efficiency(closes):
    """Causal trend/range descriptor, not a regime classifier."""
    x=list(closes)
    if len(x)<2 or not all(isfinite(v) and v>0 for v in x):
        raise ValueError("invalid closes")
    path=sum(abs(b-a) for a,b in zip(x,x[1:]))
    return abs(x[-1]-x[0])/path if path else 0.0
