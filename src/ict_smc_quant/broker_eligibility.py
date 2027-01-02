"""Evidence-bound gross risk diagnostic; never authorizes a broker reservation."""
from datetime import datetime, timedelta, timezone
from math import isfinite
from .demo_ledger import _number,_utc

# Reuse the existing fixture governor policy ceilings rather than inventing a
# second set of thresholds. A gross preview is not a gate-approved trade.
def risk_projection(account:dict, candidate:dict) -> tuple[dict,list[str]]:
    from .durable_risk import MAX_LIMITS
    limits=MAX_LIMITS
    blockers=[
        "authoritative_day_peak_equity_and_cashflow_not_verified",
        "verified_cost_gap_and_slippage_reserve_missing",
        "broker_history_and_inventory_atomicity_unverified",
        "actual_broker_bound_risk_reservations_uncommissioned",
        "approved_strategy_forward_evidence_required",
        "actual_demo_order_lifecycle_uncommissioned",
    ]
    def read(mapping,key,*,positive=False):
        try:
            value=_number(mapping.get(key),minimum=0)
            if positive and value<=0:raise ValueError("nonpositive")
            return value
        except (ValueError,TypeError,OverflowError):
            blockers.append(key+"_unverified")
            return None
    def add(*values):
        if any(x is None for x in values):return None
        result=sum(values)
        return result if isfinite(result) else None
    def ratio(a,b):
        if a is None or b is None or b<=0:return None
        r=a/b
        return r if isfinite(r) else None
    eq_values=(read(account,"equity",positive=True),read(candidate,"equity_observed",positive=True))
    equity=min(eq_values) if all(v is not None for v in eq_values) else None
    open_loss=read(account,"gross_stop_loss")
    trade_loss=read(candidate,"gross_stop_loss")
    stop_total=add(open_loss,trade_loss)
    open_notional=read(account,"gross_notional_account")
    trade_notional=read(candidate,"gross_notional_account")
    notional_total=add(open_notional,trade_notional)
    margin=read(candidate,"estimated_margin",positive=True)
    free_values=(read(account,"free_margin"),read(candidate,"free_margin"))
    free=min(free_values) if all(v is not None for v in free_values) else None
    headroom=None if margin is None or free is None else free-margin
    start=read(account,"opening_equity_observed",positive=True)
    peak=read(account,"observed_policy_day_peak_equity",positive=True)
    daily_projected=ratio(add(max(0.,start-equity),stop_total),start) if start is not None and equity is not None else None
    dd_projected=ratio(add(max(0.,peak-equity),stop_total),peak) if peak is not None and equity is not None else None
    trade_fraction=ratio(trade_loss,equity);aggregate_fraction=ratio(stop_total,equity)
    leverage=ratio(notional_total,equity)
    checks=((trade_fraction,limits.trade_fraction,"trade_gross_risk_exceeds_paper_ceiling",False),
            (aggregate_fraction,limits.daily_loss_fraction,"aggregate_gross_risk_exceeds_paper_daily_ceiling",True),
            (daily_projected,limits.daily_loss_fraction,"projected_observed_daily_loss_exceeds_ceiling",True),
            (dd_projected,limits.drawdown_fraction,"projected_observed_drawdown_exceeds_ceiling",True),
            (leverage,limits.gross_leverage,"projected_gross_leverage_exceeds_ceiling",False))
    for value,cap,reason,inclusive in checks:
        if value is not None and (value>=cap if inclusive else value>cap):blockers.append(reason)
    if headroom is not None and headroom<0:blockers.append("candidate_margin_exceeds_free_margin")
    for item in account.get("blockers",[]):blockers.append("account:"+str(item))
    for item in candidate.get("blockers",[]):blockers.append("candidate:"+str(item))
    return {"currency":account.get("currency"),"conservative_equity_observed":equity,
            "candidate_gross_stop_loss":trade_loss,"aggregate_gross_stop_loss":stop_total,
            "candidate_gross_stop_fraction":trade_fraction,"aggregate_gross_stop_fraction":aggregate_fraction,
            "projected_observed_daily_loss_fraction":daily_projected,
            "projected_observed_drawdown_fraction":dd_projected,
            "projected_gross_notional_account":notional_total,"projected_gross_leverage":leverage,
            "candidate_estimated_margin":margin,"free_margin_after_estimate":headroom,
            "all_values_gross_and_diagnostic":True},list(dict.fromkeys(blockers))
