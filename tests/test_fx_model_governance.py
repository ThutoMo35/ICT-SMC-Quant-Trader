from datetime import datetime,timedelta,timezone
from decimal import Decimal
from random import Random
from dataclasses import replace
import pytest
from ict_smc_quant.mirror_descent import ResolvedForecastRound,model_pool_review
from ict_smc_quant.currency import FXRate,CurrencyFactorPosition,currency_factor_review
from ict_smc_quant.internal_intelligence import FXFrictionEvidence,ForecastScope,ModelEstimate,fx_friction_review

T=datetime(2026,1,5,12,tzinfo=timezone.utc)

def fixture(*, crowd_correct=True):
    rng=Random(42);rows=[]
    for i in range(80):
        t=T-timedelta(hours=160-i*2)
        a=rng.uniform(-15,15);b=rng.uniform(-30,30)
        # Planted fixture only: known informative signal and 119 redundant/noisy variants.
        ps=tuple((f"m{k:03}","v1",a if (k<100)==crowd_correct else b) for k in range(120))
        rows.append(ResolvedForecastRound("EURUSD","SIM","buy",4,t,t+timedelta(hours=1),ps,a*1.05))
    return rows,tuple((f"m{k:03}","v1",2. if k<100 else 1.) for k in range(120))

def review(rows,current):
    return model_pool_review(rows,current,instrument="EURUSD",venue="SIM",side="buy",horizon_bars=4,as_of=T)

def test_120_streams_deduplicate_and_keep_advisory():
    rows,current=fixture(crowd_correct=False);r=review(rows,current)
    assert r["input_models"]==120 and r["clusters"]==2
    assert len(r["representatives"])<=2 and r["prequential_mae_bps"]<r["equal_pool_mae_bps"]
    assert r["status"]=="advisory_review" and not r["execution_authorized"]
    assert sum(x["weight"] for x in r["representatives"])==pytest.approx(1)

def test_future_wrong_scope_versions_duplicates_and_drift_refused():
    rows,current=fixture()
    for bad in [replace(rows[-1],outcome_available_at=T),
                replace(rows[-1],side="sell"),
                replace(rows[-1],issued_at=rows[-2].issued_at),
                replace(rows[-1],predictions=rows[-1].predictions[:-1]),
                replace(rows[-1],predictions=rows[-1].predictions[:-1]+(("m119","v2",2.),))]:
        with pytest.raises(ValueError):review(rows[:-1]+[bad],current)
    with pytest.raises(ValueError):review(rows,current[:-1]+(current[0],))
    r=review(rows,tuple((a,b,999.) for a,b,_ in current))
    assert r["status"]=="advisory_unqualified" and r["outside_training_prediction_range"]
    assert review(rows[:20],current)["status"]=="insufficient_resolved_history"

@pytest.mark.parametrize("side",["buy","sell"])
def test_cost_hurdle_is_side_relative_and_includes_swap_commission(side):
    scope=ForecastScope(side,100,99 if side=="buy" else 101,102 if side=="buy" else 98,4)
    est=ModelEstimate("id","EURUSD","SIM",T,T-timedelta(days=1),20,1,"v1",scope)
    evidence=FXFrictionEvidence("EURUSD","SIM",side,4,T,2,1,1,1,"fixture")
    def f(e):return fx_friction_review(e,[est],instrument="EURUSD",venue="SIM",scope=scope,as_of=T)
    assert f(evidence)["status"]=="advisory_cost_clear"
    assert f(replace(evidence,adverse_swap_bps=10))["status"]=="below_full_cost_hurdle"
    assert f(replace(evidence,available_at=T-timedelta(seconds=6)))["status"]=="cost_evidence_unavailable"
    assert f(replace(evidence,roundtrip_commission_bps=None))["status"]=="cost_evidence_unavailable"
    assert f(None)["status"]=="cost_evidence_unavailable"

def test_currency_concentration_identifies_shared_usd_leg_and_does_not_resize():
    p=[CurrencyFactorPosition("a","EUR","USD",Decimal(3500),Decimal("1.20")),
       CurrencyFactorPosition("b","GBP","USD",Decimal(3000),Decimal("1.30"))]
    rates=[FXRate("EUR","USD",Decimal("1.20"),T,T,"fixture"),
           FXRate("GBP","USD",Decimal("1.30"),T,T,"fixture")]
    r=currency_factor_review(p,rates=rates,reporting_currency="USD",as_of=T,max_age=timedelta(seconds=5),
                             equity=Decimal(10000),net_cap_fraction=Decimal(".4"))
    assert Decimal(r["net"]["USD"])==Decimal(-8100)
    assert r["breaches"]==["EUR","USD"] and p[0].signed_base_units==Decimal(3500)
    assert not r["execution_authorized"]
    with pytest.raises(ValueError):currency_factor_review(p,rates=[],reporting_currency="USD",as_of=T,
                   max_age=timedelta(seconds=5),equity=Decimal(10000),net_cap_fraction=Decimal(".4"))


def test_pruning_can_worsen_results_and_is_not_automatically_approved():
    rows,current=fixture(crowd_correct=True)
    r=review(rows,current)
    assert r["prequential_mae_bps"]>r["equal_pool_mae_bps"]
    assert r["status"]=="advisory_unqualified" and not r["promotion_allowed"]

def test_model_pool_exposes_aligned_error_breadth_without_selection_leakage():
    rows,current=fixture(crowd_correct=False)
    original=review(rows,current)
    b=original["forecast_error_breadth"]
    assert b["selection_all"]["models"]==120
    assert 1<=b["selection_all"]["effective_error_breadth"]<2
    assert b["evaluation_all"]["observations"]==40
    assert b["evaluation_selected"]["models"]==len(original["representatives"])
    assert b["evaluation_selected"]["execution_authorized"] is False
    assert b["selection_all"]["effective_error_breadth"]==pytest.approx(
        b["selection_all"]["measurable_breadth"])
    revised=review(rows[:40]+[replace(r,realized_gross_bps=r.realized_gross_bps+40) for r in rows[40:]],current)
    assert revised["forecast_error_breadth"]["selection_all"]==b["selection_all"]
    assert revised["forecast_error_breadth"]["selection_selected"]==b["selection_selected"]
    assert not revised["execution_authorized"] and not revised["promotion_allowed"]
