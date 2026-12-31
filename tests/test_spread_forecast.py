"""Cost-first spread forecasts use measured quote state and never clear risk."""
from dataclasses import replace
from datetime import datetime,timedelta,timezone
import math
import pytest
from ict_smc_quant.tick_data import TickQuote
from ict_smc_quant.internal_intelligence import FXFrictionEvidence,ForecastScope,ModelEstimate,fx_friction_review

T=datetime(2026,1,5,12,tzinfo=timezone.utc)
STEP=timedelta(minutes=15)


def obs(at,spread,*,instrument="EURUSD",source="fixture",venue="SIM",delay=0,seq=0):
    from ict_smc_quant.spread_forecast import TimedSpreadQuote
    # Exactly 100 mid, spread in basis points.
    q=TickQuote(instrument,source,at,100-spread/200,100+spread/200,0,0,seq,"a"*64)
    return TimedSpreadQuote(q,venue,at+timedelta(seconds=delay),"observed_receipt")


def window(start,spread=2,**kw):
    from ict_smc_quant.spread_forecast import aggregate_spread_windows
    data=[obs(start+timedelta(seconds=s),spread,seq=s,**kw) for s in range(0,900,30)]
    return aggregate_spread_windows(data,instrument=kw.get("instrument","EURUSD"),venue=kw.get("venue","SIM"),source_id=kw.get("source","fixture"),
        receipt_basis="observed_receipt",start=start,end=start+STEP,as_of=start+STEP+timedelta(seconds=5))[0]


def history(at=T,days=12,**kw):
    # Prior same-session observed intervals, positive spread values.
    return [window(at-timedelta(days=d)+i*STEP,spread=2+(i%3),**kw) for d in range(days,0,-1) for i in range(4)]+[window(at-STEP,spread=2,**kw)]


def test_duration_weighted_spread_and_gap_not_imputed():
    from ict_smc_quant.spread_forecast import aggregate_spread_windows
    rows=[obs(T+timedelta(seconds=s),1 if s<750 else 8,seq=s) for s in range(0,900,30)]
    kw=dict(instrument="EURUSD",venue="SIM",source_id="fixture",receipt_basis="observed_receipt",
            start=T,end=T+STEP,as_of=T+STEP)
    w=aggregate_spread_windows(rows,**kw)[0]
    assert w.status=="complete" and w.covered_seconds==900
    assert w.mean_bps==pytest.approx((750+150*8)/900)
    assert w.high_bps==pytest.approx(8)
    assert w.last_bps==pytest.approx(8)
    gap=aggregate_spread_windows([x for x in rows if x.quote.timestamp<T+timedelta(seconds=400) or x.quote.timestamp>T+timedelta(seconds=500)],**kw)[0]
    assert gap.status=="incomplete" and gap.covered_seconds<900
    assert gap.high_bps is None and gap.last_bps is None


@pytest.mark.parametrize("variant",["wrong_scope","wrong_venue","wrong_source","future_receipt","nonmonotonic","duplicate"])
def test_invalid_quote_history_rejected(variant):
    from ict_smc_quant.spread_forecast import aggregate_spread_windows
    rows=[obs(T+timedelta(seconds=s),2,seq=s) for s in range(0,900,30)]
    if variant=="wrong_scope":rows[2]=obs(T+timedelta(seconds=60),2,instrument="GBPUSD")
    elif variant=="wrong_venue":rows[2]=obs(T+timedelta(seconds=60),2,venue="OTHER")
    elif variant=="wrong_source":rows[2]=obs(T+timedelta(seconds=60),2,source="Other")
    elif variant=="future_receipt":rows[-1]=obs(T+timedelta(seconds=870),2,delay=40)
    elif variant=="nonmonotonic":rows[2],rows[3]=rows[3],rows[2]
    else:rows.insert(2,rows[1])
    with pytest.raises(ValueError):
        aggregate_spread_windows(rows,instrument="EURUSD",venue="SIM",source_id="fixture",
            receipt_basis="observed_receipt",start=T,end=T+STEP,as_of=T+STEP)


def test_forecast_excludes_future_and_unmatured_windows():
    from ict_smc_quant.spread_forecast import forecast_spread
    rows=history()
    f=forecast_spread(rows,as_of=T,horizon_bars=1)
    assert f.status=="advisory_forecast" and f.sample_count>=20
    assert f.upper_bps==pytest.approx(4)
    assert forecast_spread(rows+[window(T,spread=80)],as_of=T,horizon_bars=1)==f
    stale=replace(rows[-1],available_at=T+timedelta(seconds=1))
    assert forecast_spread(rows[:-1]+[stale],as_of=T,horizon_bars=1).status=="unavailable"
    assert forecast_spread(rows[:4],as_of=T,horizon_bars=1).status=="unavailable"


@pytest.mark.parametrize("side",["buy","sell"])
def test_existing_cost_hurdle_only_increases_on_forecast(side):
    from ict_smc_quant.spread_forecast import forecast_spread
    scope=ForecastScope(side,100,99 if side=="buy" else 101,102 if side=="buy" else 98,1)
    est=ModelEstimate("m","EURUSD","SIM",T,T-timedelta(days=1),12,1,"v1",scope)
    e=FXFrictionEvidence("EURUSD","SIM",side,1,T,1,1,0,0,"fixture")
    def review(e):return fx_friction_review(e,[est],instrument="EURUSD",venue="SIM",scope=scope,as_of=T)
    assert review(e)["status"]=="advisory_cost_clear"
    f=forecast_spread(history(),as_of=T,horizon_bars=1)
    adjusted=review(replace(e,spread_forecast=f))
    assert adjusted["status"]=="below_full_cost_hurdle"
    assert adjusted["observed_spread_bps"]==1 and adjusted["supplemental_spread_reserve_bps"]==pytest.approx(3)
    assert adjusted["required_gross_lower_bps"]==pytest.approx(12.5)
    costly=replace(e,spread_bps=20,spread_forecast=f)
    assert review(costly)["supplemental_spread_reserve_bps"]==0
    assert review(costly)["required_gross_lower_bps"]==pytest.approx(52.5)
    assert review(replace(e,spread_forecast=replace(f,source_id="other")))["status"]=="cost_evidence_unavailable"
    assert review(replace(e,spread_forecast=replace(f,issued_at=T-STEP)))["status"]=="cost_evidence_unavailable"


def test_runtime_optional_spread_reserve_is_veto_only():
    from ict_smc_quant.spread_forecast import forecast_spread
    from test_unified_runtime import runtime,cycle,T as RT_T
    rt=runtime()
    # The actual runtime's instrument/venue differ from this EUR fixture.
    # An explicitly supplied incompatible forecast must not reserve risk.
    f=forecast_spread(history(),as_of=T,horizon_bars=1)
    e=FXFrictionEvidence("EURUSD","SIM","buy",1,RT_T,1,1,0,0,"fixture",spread_forecast=f)
    r=cycle(rt,fx_friction=e)
    assert r["status"]=="abstain" and r["trace"]["reason"]=="spread_forecast_unqualified"
    assert rt.book.snapshot.reserved_loss==0
    rt=runtime()
    r=cycle(rt,require_spread_forecast=True)
    assert r["status"]=="abstain" and r["trace"]["reason"]=="spread_forecast_unqualified"
    assert rt.book.snapshot.reserved_loss==0


def test_runtime_matching_forecast_adds_cost_only_and_binds_policy():
    from ict_smc_quant.spread_forecast import forecast_spread
    from test_unified_runtime import runtime,cycle
    rows=history(days=32,instrument="X")
    f=forecast_spread(rows,as_of=T,horizon_bars=4)
    assert f.status=="advisory_forecast"
    # Actual current spread of 20 bps still blocks even a smaller forecast.
    e=FXFrictionEvidence("X","SIM","buy",4,T,20,1,0,0,"fixture",spread_forecast=f)
    rt=runtime();r=cycle(rt,fx_friction=e)
    assert r["trace"]["reason"]=="spread_forecast_unqualified"
    assert r["fx_friction_review"]["supplemental_spread_reserve_bps"]==0
    assert rt.book.snapshot.reserved_loss==0
    # Qualified price estimate remains subject to existing risk governor.
    e=replace(e,spread_bps=1)
    r=cycle(runtime(),fx_friction=e)
    assert r["status"]=="paper_pending"
    assert r["paper_decision_receipt"]["policy"]["required_gates"]["spread_forecast"] is True
    assert r["paper_decision_receipt"]["policy"]["spread_forecast_policy"]["source_id"]=="fixture"
    assert r["fx_friction_review"]["supplemental_spread_reserve_bps"]>0
    assert cycle(runtime(killed=True),fx_friction=e)["status"]!="paper_pending"


def test_prequential_evaluation_and_horizon_alignment():
    from ict_smc_quant.spread_forecast import forecast_spread,evaluate_spread_forecasts
    rows=history(days=32)
    result=evaluate_spread_forecasts(rows+[window(T,spread=9),window(T+STEP,spread=1)],
                                     start=T,end=T+2*STEP,horizon_bars=1)
    assert result["metrics"]["session_q90"]["count"]==2
    assert result["metrics"]["session_q90"]["empirical_coverage"]==.5
    assert result["statistical_qualification"]=="unverified" and not result["promotion_allowed"]
    with pytest.raises(ValueError):forecast_spread(rows,as_of=T+timedelta(seconds=1),horizon_bars=1)
    f=forecast_spread(rows,as_of=T,horizon_bars=4)
    assert f.sample_count>=20 and f.horizon_bars==4


def test_late_receipts_and_mixed_source_basis():
    from ict_smc_quant.spread_forecast import aggregate_spread_windows,TimedSpreadQuote
    rows=[obs(T+timedelta(seconds=s),2,seq=s,delay=1) for s in range(0,900,30)]
    # Delayed last observation only received after the window closed.
    rows[-1]=obs(T+timedelta(seconds=870),2,delay=34)
    kw=dict(instrument="EURUSD",venue="SIM",source_id="fixture",
            receipt_basis="observed_receipt",start=T,end=T+STEP,as_of=T+STEP+timedelta(seconds=5))
    w=aggregate_spread_windows(rows,**kw)[0]
    assert w.status=="complete" and w.available_at==T+STEP+timedelta(seconds=4)
    with pytest.raises(ValueError):
        TimedSpreadQuote(rows[0].quote,"SIM",rows[0].received_at,"archive_event_time_assumption")


def test_reserve_retains_more_conservative_all_session_control():
    from ict_smc_quant.spread_forecast import forecast_spread
    f=forecast_spread(history(),as_of=T,horizon_bars=1)
    scope=ForecastScope("buy",100,99,102,1)
    est=ModelEstimate("m","EURUSD","SIM",T,T-timedelta(days=1),12,1,"v1",scope)
    e=FXFrictionEvidence("EURUSD","SIM","buy",1,T,1,1,0,0,"fixture",
                         spread_forecast=replace(f,all_session_upper_bps=8))
    r=fx_friction_review(e,[est],instrument="EURUSD",venue="SIM",scope=scope,as_of=T)
    assert r["forecast_upper_bps"]==8 and r["supplemental_spread_reserve_bps"]==7
    assert r["status"]=="below_full_cost_hurdle"
    with pytest.raises(ValueError):
        replace(f,session="not_the_actual_session")


def test_prospective_mode_does_not_use_archive_receipt_assumption():
    from ict_smc_quant.spread_forecast import forecast_spread
    from test_unified_runtime import runtime,cycle
    from ict_smc_quant.unified_runtime import UnifiedRuntime
    rows=history(days=32,instrument="X")
    f=forecast_spread(rows,as_of=T,horizon_bars=4)
    e=FXFrictionEvidence("X","SIM","buy",4,T,1,1,0,0,"fixture",
                         spread_forecast=replace(f,receipt_basis="archive_event_time_assumption"))
    base=runtime()
    rt=UnifiedRuntime(base.book,"X","SIM",quote_currency="USD",account_currency="USD",
                      max_spread=.2,round_trip_cost=1,evidence_mode="PROSPECTIVE_PAPER",
                      cohort_id="new-prospective-fixture")
    r=cycle(rt,fx_friction=e)
    assert r["trace"]["reason"]=="spread_forecast_unqualified"
    assert rt.book.snapshot.reserved_loss==0


def test_finite_input_overflow_cannot_emit_nonfinite_cost_review():
    scope=ForecastScope("buy",100,99,102,1)
    est=ModelEstimate("m","EURUSD","SIM",T,T-timedelta(days=1),-1.6e308,0,"v1",scope)
    e=FXFrictionEvidence("EURUSD","SIM","buy",1,T,6e307,0,0,0,"fixture")
    r=fx_friction_review(e,[est],instrument="EURUSD",venue="SIM",scope=scope,as_of=T)
    assert r["status"]=="cost_evidence_unavailable"
    import json
    json.dumps(r,allow_nan=False)
