"""Pure research calculations; no broker actions or authorization."""
from math import isfinite

def ratchet(previous, candidate, direction):
    if direction not in (1,-1) or not all(isfinite(v) and v>0 for v in (previous,candidate)):
        raise ValueError("invalid stop")
    return max(previous,candidate) if direction==1 else min(previous,candidate)

def activated_trailing_stop(*, entry, initial_stop, previous, mark, direction,
                            distance, activation_distance=None, minimum_step=None):
    """One-way quote/closed-bar ratchet after a favorable move, no fill claim.

    Defaults: one initial price-risk distance to arm, 10% of trailing
    distance per ratchet. The current executable mark stays strictly beyond
    the proposed stop. Broker grid/freeze/stop-level constraints are not
    implied by this pure research computation.
    """
    risk=direction*(entry-initial_stop)
    activation=risk if activation_distance is None else activation_distance
    step=distance*.1 if minimum_step is None else minimum_step
    if (direction not in (-1,1) or
        not all(isfinite(v) for v in (entry,initial_stop,previous,mark,distance,activation,step,risk)) or
        min(entry,initial_stop,previous,mark,distance,risk)<=0 or activation<0 or step<0 or
        direction*(previous-initial_stop)<0):
        raise ValueError("invalid trailing context")
    if direction*(mark-entry)<activation:return previous
    candidate=mark-direction*distance
    if not isfinite(candidate) or candidate<=0 or direction*(mark-candidate)<=0:return previous
    if direction*(candidate-previous)<step:return previous
    return ratchet(previous,candidate,direction)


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


def broker_trailing_preview(*, side, entry, initial_stop, previous_stop, target,
                            bid, ask, atr, tick_size, point, stops_level,
                            freeze_level, max_spread, quote_freshness_verified,
                            inventory_verified, atr_multiplier=3., activation_r=1.,
                            step_fraction=.1):
    """Read-only advisory for a known protected position; never modify it.

    Exact position ownership, native broker contract, quote/position freshness
    must be independently established first. No claim of broker acceptance.
    """
    from decimal import Decimal, ROUND_FLOOR, ROUND_CEILING
    from .order_simulation import liquidation_price, protection_crossings
    def hold(reason):
        return {"status":"hold","reason":reason,"proposed_stop":None,
                "preserve_target":target,"execution_authorized":False,"order_authority":False}
    if quote_freshness_verified is not True or inventory_verified is not True:
        return hold("unverified_quote_or_inventory")
    values=(entry,initial_stop,previous_stop,target,bid,ask,atr,tick_size,point,max_spread,atr_multiplier,activation_r,step_fraction)
    if (not all(isinstance(v,(float,int)) and not isinstance(v,bool) and isfinite(v) for v in values)
            or min(entry,initial_stop,previous_stop,target,bid,ask,atr,tick_size,point,atr_multiplier,activation_r,step_fraction)<=0
            or max_spread<0 or type(stops_level) is not int or type(freeze_level) is not int
            or min(stops_level,freeze_level)<0 or side not in ("buy","sell") or bid>ask):
        return hold("invalid_contract_or_position")
    d=1 if side=="buy" else -1
    mark=liquidation_price(side,bid,ask);risk=d*(entry-initial_stop)
    if risk<=0 or d*(previous_stop-initial_stop)<0 or d*(target-entry)<=0 or d*(target-previous_stop)<=0:
        return hold("invalid_or_loosened_protection")
    if any(protection_crossings(side,bid,ask,stop=previous_stop,target=target)):
        return hold("existing_protection_crossed")
    from math import ulp
    if (max_spread==0 and ask>bid) or ask-bid>max_spread+ulp(ask):
        return hold("spread_too_wide")
    grid=Decimal(str(tick_size))
    def aligned(price):
        scaled=Decimal(str(price))/grid
        return scaled==scaled.to_integral_value()
    if not all(aligned(x) for x in (initial_stop,previous_stop,target)):
        return hold("protection_off_grid")
    freeze=freeze_level*point
    min_dist=stops_level*point
    if freeze>0 and min(abs(mark-previous_stop),abs(mark-target))<=freeze:
        return hold("existing_protection_in_freeze_zone")
    # Keep one tick beyond both broker distances, round away from market.
    distance=max(atr_multiplier*atr,max(freeze,min_dist)+tick_size)
    activation=activation_r*risk
    step=max(tick_size,step_fraction*distance)
    if not all(isfinite(x) for x in (distance,activation,step)):
        return hold("contract_distance_overflow")
    proposed=activated_trailing_stop(entry=entry,initial_stop=initial_stop,previous=previous_stop,
                      mark=mark,direction=d,distance=distance,activation_distance=activation,minimum_step=step)
    if proposed==previous_stop:return hold("activation_or_step_not_met")
    rounding=ROUND_FLOOR if d==1 else ROUND_CEILING
    proposed=float((Decimal(str(proposed))/grid).to_integral_value(rounding=rounding)*grid)
    if (not isfinite(proposed) or proposed<=0 or d*(proposed-previous_stop)<step or
        d*(mark-proposed)<=max(freeze,min_dist) or d*(target-proposed)<=0):
        return hold("rounded_candidate_not_safe")
    return {"status":"hypothetical_trail_preview","reason":"one_way_grid_aligned_candidate",
            "proposed_stop":proposed,"preserve_target":target,
            "execution_authorized":False,"order_authority":False}
