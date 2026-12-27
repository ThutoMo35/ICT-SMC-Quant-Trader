"""Pure shadow decision logic. Never sends orders or authorizes execution."""
from math import isfinite

def decide(*, ict_direction, profile_direction, fundamental_direction,
           probability, reward_r, loss_r, cost_r, uncertainty_r,
           fresh, news_clear, position=0):
    result={"action":"HOLD" if position else "ABSTAIN","execution_authorized":False}
    if any(x not in (-1,0,1) for x in (ict_direction,profile_direction,fundamental_direction,position)):
        raise ValueError("invalid direction")
    if not all(isfinite(x) for x in (probability,reward_r,loss_r,cost_r,uncertainty_r)) or not 0<=probability<=1 or min(reward_r,loss_r)<=0 or min(cost_r,uncertainty_r)<0:
        raise ValueError("invalid economics")
    if fresh is not True or news_clear is not True:
        return dict(result,reason="data_or_news_gate")
    edge=probability*reward_r-(1-probability)*loss_r-cost_r-uncertainty_r
    if position:
        return dict(result,action="EXIT_REVIEW" if ict_direction==-position and profile_direction==-position else "HOLD",edge_r=edge)
    if not ict_direction or profile_direction!=ict_direction or fundamental_direction==-ict_direction or edge<=0:
        return dict(result,reason="conflict_or_no_edge",edge_r=edge)
    return dict(result,action="BUY" if ict_direction==1 else "SELL",edge_r=edge)

def profile_direction(*, previous_close, close, high, low, val, vah, accepted_above, accepted_below):
    """Prior completed value area; acceptance flags must come from closed observations."""
    if not all(isfinite(x) and x>0 for x in (previous_close,close,high,low,val,vah)) or not low<=close<=high or val>=vah:
        raise ValueError("invalid prices")
    if accepted_above and accepted_below:
        return 0
    bull=(accepted_above and previous_close>vah and close>vah) or (low<val and val<close<vah and not accepted_below)
    bear=(accepted_below and previous_close<val and close<val) or (high>vah and val<close<vah and not accepted_above)
    return int(bool(bull))-int(bool(bear))
