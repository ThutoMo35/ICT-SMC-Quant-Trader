"""Pure research calculations; no broker actions or authorization."""
from math import isfinite

def ratchet(previous, candidate, direction):
    if direction not in (1,-1) or not all(isfinite(v) and v>0 for v in (previous,candidate)):
        raise ValueError("invalid stop")
    return max(previous,candidate) if direction==1 else min(previous,candidate)

def trailing_candidates(entry, initial_stop, peak, previous, atr, direction, cost_distance=0, multiplier=3):
    vals=(entry,initial_stop,peak,previous,atr,cost_distance,multiplier)
    if not all(isfinite(v) for v in vals) or direction not in (1,-1) or min(entry,initial_stop,peak,previous,atr,multiplier)<=0 or cost_distance<0:
        raise ValueError("invalid context")
    risk=direction*(entry-initial_stop)
    if risk<=0 or direction*(previous-initial_stop)<0 or direction*(peak-entry)<0:
        raise ValueError("invalid risk state")
    gain=direction*(peak-entry)/risk
    proposals={}
    if gain>=1:
        be=entry+direction*cost_distance
        if direction*(peak-be)>0: proposals["cost_break_even"]=ratchet(previous,be,direction)
    if gain>=2:
        c=peak-direction*multiplier*atr
        if c>0: proposals["chandelier"]=ratchet(previous,c,direction)
        c=entry+direction*(int(gain)-1)*risk
        if c>0: proposals["stepped_r"]=ratchet(previous,c,direction)
    return dict(peak_r=gain,proposals=proposals,execution_authorized=False)

def realized_r(entry, initial_stop, direction, exits, total_cost):
    """Exits are (fraction of original quantity, actual exit price).
    Costs expressed in price units per original unit, including all fills.
    """
    exits=list(exits)
    if direction not in (1,-1) or not all(isfinite(v) for v in (entry,initial_stop,total_cost)) or min(entry,initial_stop)<=0 or total_cost<0:
        raise ValueError("invalid trade")
    risk=direction*(entry-initial_stop)
    if risk<=0 or not exits or any(not isfinite(f) or not isfinite(p) or f<=0 or p<=0 for f,p in exits) or abs(sum(f for f,p in exits)-1)>1e-9:
        raise ValueError("invalid exits")
    return (sum(f*direction*(p-entry) for f,p in exits)-total_cost)/risk

def break_even_win_rate(reward_r, loss_r=1, cost_r=0):
    if not all(isfinite(v) for v in (reward_r,loss_r,cost_r)) or min(reward_r,loss_r)<=0 or cost_r<0:
        raise ValueError("invalid payoff")
    return (loss_r+cost_r)/(reward_r+loss_r)
