"""Research protection proposals, not execution authority."""
from math import isfinite
from .entry_context import stop_proposal
from .exit_research import trailing_candidates

def plan(entry,invalidation,atr,spread,direction,levels=(),reward_r=2.,trail_atr=3.):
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
    return dict(stop=s["stop"],target=target,risk_distance=risk,
        reward_r=d*(target-entry)/risk,breakeven_after=risk,
        trailing_distance=trail_atr*atr,target_kind="liquidity_proxy" if eligible else "fixed_r",
        execution_authorized=False)
