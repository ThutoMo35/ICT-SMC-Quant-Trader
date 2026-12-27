"""Research-only linear exposure calculations in a common account currency.
Not a venue margin model or execution authorization.
"""
from math import isfinite, log, sqrt

def positive(*values):
    if not all(isfinite(v) and v>0 for v in values):
        raise ValueError("positive finite values required")

def margin_snapshot(equity, gross_notional, used_margin, maintenance, reserved=0):
    positive(equity)
    if not all(isfinite(v) and v>=0 for v in (gross_notional,used_margin,maintenance,reserved)):
        raise ValueError("invalid exposure")
    locked=used_margin+reserved
    return dict(effective_leverage=gross_notional/equity,free_margin=equity-locked,
        utilization=locked/equity,margin_level_pct=100*equity/used_margin if used_margin else None,
        excess_liquidity=equity-maintenance,execution_authorized=False)

def risk_notional(equity,risk_fraction,stop_fraction,cost_fraction):
    positive(equity,risk_fraction,stop_fraction)
    if risk_fraction>1 or not isfinite(cost_fraction) or cost_fraction<0:
        raise ValueError("invalid risk")
    return equity*risk_fraction/(stop_fraction+cost_fraction)

def linear_stress(equity, signed_notionals, shocks, maintenance, extra_cost=0):
    positive(equity)
    n=list(signed_notionals); s=list(shocks)
    if len(n)!=len(s) or not all(isfinite(v) for v in n+s+[maintenance,extra_cost]) or min(maintenance,extra_cost)<0 or any(v < -1 for v in s):
        raise ValueError("invalid scenario")
    stressed=equity+sum(a*b for a,b in zip(n,s))-extra_cost
    return dict(stressed_equity=stressed,maintenance_surplus=stressed-maintenance,
        maintenance_breach=stressed<=maintenance,execution_authorized=False)

def pip_value(units,pip_size,quote_to_account):
    positive(units,pip_size,quote_to_account)
    return units*pip_size*quote_to_account

def covered_forward(spot,base_rate,quote_rate,years):
    positive(spot)
    if not all(isfinite(v) for v in (base_rate,quote_rate,years)) or years<0:
        raise ValueError("invalid rates")
    positive(1+base_rate*years,1+quote_rate*years)
    return spot*(1+quote_rate*years)/(1+base_rate*years)

def parkinson_variance(highs,lows):
    h=list(highs); l=list(lows)
    if not h or len(h)!=len(l): raise ValueError("invalid sample")
    for a,b in zip(h,l):
        positive(a,b)
        if a<b: raise ValueError("invalid range")
    return sum(log(a/b)**2 for a,b in zip(h,l))/(4*len(h)*log(2))

def ewma_variance(previous_variance,previous_return,decay=.94):
    if not all(isfinite(v) for v in (previous_variance,previous_return,decay)) or previous_variance<0 or not 0<decay<1:
        raise ValueError("invalid variance")
    return decay*previous_variance+(1-decay)*previous_return**2

def recovery_gain(drawdown):
    if not isfinite(drawdown) or not 0<=drawdown<1: raise ValueError("invalid drawdown")
    return drawdown/(1-drawdown)
