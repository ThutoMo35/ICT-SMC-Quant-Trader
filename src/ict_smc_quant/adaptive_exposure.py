"""Independent adaptive exposure/lot diagnostics; no order authority."""
from __future__ import annotations
from dataclasses import dataclass
from math import isfinite,floor
from .durable_risk import MAX_LIMITS

@dataclass(frozen=True)
class AdaptivePolicy:
    minimum_adverse_fraction:float=.002
    atr_multiplier:float=2.
    spread_multiplier:float=3.
    max_used_margin_fraction:float=.25
    minimum_free_margin_fraction:float=.50
    commissioning_utilization:float=.50

POLICY=AdaptivePolicy()

def adverse_fraction(atr_fraction,spread_fraction):
    if any(type(x) not in (int,float) or not isfinite(x) or x<0 for x in (atr_fraction,spread_fraction)):
        raise ValueError("invalid volatility/spread")
    if atr_fraction<=0:
        raise ValueError("ATR evidence required")
    return max(POLICY.minimum_adverse_fraction,POLICY.atr_multiplier*atr_fraction,POLICY.spread_multiplier*spread_fraction)

def autolot_preview(*,equity,used_margin,free_margin,existing_stop_loss,existing_stress_loss,existing_notional,
                    stop_loss_per_lot,notional_per_lot,margin_per_lot,atr_fraction,spread_fraction,
                    minimum_lot,maximum_lot,lot_step,daily_start_equity=None,peak_equity=None,
                    validated_fractional_kelly_risk=None):
    """Conservative diagnostic sizing, independent of signal. Missing baseline/edge -> no executable lot."""
    vals=(equity,used_margin,free_margin,existing_stop_loss,existing_stress_loss,existing_notional,
          stop_loss_per_lot,notional_per_lot,margin_per_lot,minimum_lot,maximum_lot,lot_step)
    if any(type(x) not in (int,float) or not isfinite(x) or x<0 for x in vals) or min(equity,stop_loss_per_lot,notional_per_lot,margin_per_lot,minimum_lot,lot_step)<=0 or maximum_lot<minimum_lot:
        raise ValueError("invalid account, contract or risk inputs")
    stress=adverse_fraction(atr_fraction,spread_fraction)
    risk_budget=equity*MAX_LIMITS.daily_loss_fraction
    baseline=daily_start_equity is not None and peak_equity is not None
    if baseline:
        if min(daily_start_equity,peak_equity)<=0 or not all(isfinite(x) for x in (daily_start_equity,peak_equity)):
            raise ValueError("invalid baseline")
        risk_budget=max(0,min(risk_budget,daily_start_equity*MAX_LIMITS.daily_loss_fraction-max(0,daily_start_equity-equity),
                              peak_equity*MAX_LIMITS.drawdown_fraction-max(0,peak_equity-equity)))
    trade_budget=min(equity*MAX_LIMITS.trade_fraction,risk_budget)
    if validated_fractional_kelly_risk is not None:
        if not isfinite(validated_fractional_kelly_risk) or not 0<=validated_fractional_kelly_risk<=MAX_LIMITS.trade_fraction:
            raise ValueError("invalid validated risk fraction")
        trade_budget=min(trade_budget,equity*validated_fractional_kelly_risk)
    stress_per_lot=notional_per_lot*stress
    if not isfinite(stress_per_lot) or stress_per_lot<=0:raise ValueError("invalid stressed loss")
    stress_room=max(0,risk_budget-existing_stress_loss)
    margin_room=max(0,min(equity*POLICY.max_used_margin_fraction-used_margin,
                          free_margin-equity*POLICY.minimum_free_margin_fraction))
    caps={"broker_maximum":maximum_lot,"trade_stop_budget":trade_budget/stop_loss_per_lot,
          "aggregate_stop_budget":max(0,risk_budget-existing_stop_loss)/stop_loss_per_lot,
          "volatility_stress_budget":stress_room/stress_per_lot,"margin_budget":margin_room/margin_per_lot}
    binding=min(caps,key=caps.get);raw=caps[binding]
    def quantize(x):
        v=floor(x/lot_step)*lot_step
        return max(0,v-lot_step) if v>x else v
    maximum=quantize(raw)
    selected=quantize(raw*POLICY.commissioning_utilization)
    if maximum<minimum_lot:maximum=0.
    if selected<minimum_lot:selected=0.
    dynamic_cap=(existing_notional+stress_room/stress)/equity
    if not all(isfinite(v) for v in (maximum,selected,dynamic_cap)):
        raise ValueError("nonfinite adaptive result")
    return {"adverse_move_fraction":stress,"budget":risk_budget,"trade_budget":trade_budget,"maximum_diagnostic_lot":maximum,
            "commissioning_lot":selected,"binding_constraint":binding,"stress_implied_gross_leverage_cap":dynamic_cap,
            "gross_notional_is_not_fixed_1x":True,"policy_baseline_verified":False,"validated_edge_attested":False,
            "strategy_execution_lot":0.,"execution_authorized":False}


def adaptive_shadow_gate(proposal,snapshot,*,preview,now):
    """Use existing independent simulation gate; never substitute a live authority.

    The preview must be from the caller's trusted matched market evidence.
    Missing or zero capacity stays blocked.
    """
    from .risk_boundary import Limits,evaluate
    if not isinstance(preview,dict) or preview.get("execution_authorized") is not False:
        return ("adaptive_evidence_unavailable",)
    cap=preview.get("stress_implied_gross_leverage_cap")
    maximum=preview.get("maximum_diagnostic_lot")
    if any(type(x) not in (float,int) or not isfinite(x) or x<=0 for x in (cap,maximum)):
        return ("adaptive_capacity_unavailable",)
    if proposal.quantity>maximum:return ("adaptive_lot_exceeds_capacity",)
    policy=Limits(MAX_LIMITS.trade_fraction,MAX_LIMITS.daily_loss_fraction,MAX_LIMITS.drawdown_fraction,cap,MAX_LIMITS.max_age_seconds)
    return evaluate(proposal,snapshot,policy,now,mode="simulation")


def reference_volatility_scale(*,target,sample,alternatives):
    """Down-only reference-portfolio scale, not a lot or broker risk limit.

    Data provenance and common basis must be established by the calling
    research diagnostic. Lower alternative risk never authorizes more
    exposure than the ordinary sample estimate. A zero estimate is not
    an assertion of safety. The existing independent lot/margin gate
    is not modified by this helper.
    """
    from numbers import Real
    def valid(x):
        try:return isinstance(x,Real) and not isinstance(x,bool) and isfinite(x)
        except (TypeError,OverflowError):return False
    if (type(alternatives) not in (list,tuple) or not 1<=len(alternatives)<=16
            or not valid(target) or not 0<target<=1 or not valid(sample) or sample<0
            or any(not valid(v) or v<0 for v in alternatives)):
        raise ValueError("invalid reference volatility evidence")
    if sample==0:
        return dict(sample_only_scale=None,down_only_scale=0.,status="zero_sample_variance",
                    execution_authorized=False)
    ceiling=min(1.,target/sample)
    return dict(sample_only_scale=ceiling,down_only_scale=min(ceiling,1.,target/max(sample,*alternatives)),
                status="reference_diagnostic_only",execution_authorized=False)
