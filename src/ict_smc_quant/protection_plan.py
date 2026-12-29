"""Research protection proposals, not execution authority."""
from math import isfinite
from .entry_context import stop_proposal
from .exit_research import trailing_candidates

def plan(entry,invalidation,atr,spread,direction,levels=(),reward_r=2.,trail_atr=3., *, round_trip_cost=None):
    if not all(isfinite(x) and x>0 for x in (reward_r,trail_atr)):
        raise ValueError("invalid policy")
    s=stop_proposal(entry,invalidation,atr,spread,direction)
    d=1 if direction=="bullish" else -1
    risk=s["distance"]
    levels=list(levels)
    if any(not isfinite(x) or x<=0 for x in levels): raise ValueError("invalid liquidity levels")
    eligible=sorted((x for x in levels if d*(x-entry)>=reward_r*risk),key=lambda x:abs(x-entry))
    target=eligible[0] if eligible else entry+d*reward_r*risk
    if target<=0: raise ValueError("invalid target")
    # Cost is in price units per unit of position, including spread once.
    if round_trip_cost is not None and (not isfinite(round_trip_cost) or round_trip_cost<0):
        raise ValueError("invalid round-trip cost")
    net_reward_r = None if round_trip_cost is None else (d*(target-entry)-round_trip_cost)/(risk+round_trip_cost)
    return dict(net_reward_r=net_reward_r, cost_known=round_trip_cost is not None, stop=s["stop"],target=target,risk_distance=risk,
        reward_r=d*(target-entry)/risk,breakeven_after=risk,
        trailing_distance=trail_atr*atr,trailing_activation=risk,trailing_step=.1*trail_atr*atr,target_kind="liquidity_proxy" if eligible else "fixed_r",
        execution_authorized=False)
