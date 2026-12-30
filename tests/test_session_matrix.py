from datetime import datetime,timedelta,timezone
from dataclasses import replace
import pytest
from ict_smc_quant.contracts import MarketBar
from ict_smc_quant.temporal import session_profile
from ict_smc_quant.session_matrix import channel_signals,affinity_review,evaluate_session_matrix
from ict_smc_quant.crt_orb import scan_orb,ORBConfig

UTC=timezone.utc;T=datetime(2026,10,5,8,tzinfo=UTC);STEP=timedelta(minutes=15)
def bars(n=60):
    return [MarketBar("X","SIM","15m",T+i*STEP,T+(i+1)*STEP,100+i/10,101+i/10,99+i/10,100.1+i/10) for i in range(n)]
def test_overlap_and_dst_and_crypto_weekend():
    a=session_profile(datetime(2026,10,5,13,tzinfo=UTC))
    z=session_profile(datetime(2026,12,7,13,tzinfo=UTC))
    assert "london" in a["active_sessions"] and "new_york" in a["active_sessions"] and a["overlap"]
    assert "ict_new_york" in a["killzones"] and "ict_new_york" in z["killzones"]
    assert session_profile(datetime(2026,12,26,13,tzinfo=UTC),crypto=True)["session"]=="crypto_weekend"
    assert session_profile(datetime(2026,12,26,13,tzinfo=UTC))["session"]=="fx_closed"
def test_channels_causal_and_finite():
    a=channel_signals(bars(40));b=channel_signals(bars(60))
    assert a==b[:len(a)]
    assert all(x["upper"]>x["mid"]>x["lower"] for x in a)
def test_orb_cannot_use_late_or_gapped_opening():
    data=bars(8);cfg=ORBConfig(timezone="UTC",session_start="08:00",opening_range_bars=2)
    assert not scan_orb(data[1:],cfg)
    assert not scan_orb(data[:1]+data[2:],cfg)
def test_scope_and_no_qualification_fail_closed():
    assert affinity_review(None,instrument="X",venue="SIM",strategy="crt",at=T)["status"]=="abstain"
    assert affinity_review({"instrument":"OTHER","venue":"SIM"},instrument="X",venue="SIM",strategy="crt",at=T)["status"]=="abstain"
def test_matrix_emits_all_rules_and_never_authorizes():
    r=evaluate_session_matrix(bars(80),start=T,split=T+timedelta(hours=10),end=T+timedelta(days=2))
    assert len([x for x in r["cells"] if x["bucket"]=="ALL"])==15
    assert not r["promotion_allowed"] and not r["execution_authorized"]


def test_central_readiness_is_not_a_promotion_gate():
    from ict_smc_quant.internal_intelligence import optimization_needs_check
    r=optimization_needs_check({"cells":[],"segments":2},{"variants":{}})
    assert "no_session_cell_passes_discovery_and_later_cost_stress" in r["needs"]
    assert "model_training_unavailable_or_insufficient" in r["needs"]
    assert "data_gaps_require_venue_calendar_and_quote_validation" in r["needs"]
    assert not r["promotion_allowed"] and not r["execution_authorized"]


def test_central_learning_report_exposes_prior_viewed_deficits():
    from ict_smc_quant.internal_intelligence import optimization_needs_check
    r=optimization_needs_check({"cells":[]},{"variants":{}})
    a=r["historical_learning_audit"]
    assert a["prior_viewed_development"] and not a["execution_authorized"]
    assert "historical_supervised_and_hybrid_models_do_not_beat_prior" in r["needs"]
    assert "historical_sequence_and_lora_models_do_not_beat_simple_mean" in r["needs"]


def test_dependent_stack_audit_reports_nonqualification():
    from ict_smc_quant.internal_intelligence import optimization_needs_check
    r=optimization_needs_check({"cells":[]},{"variants":{}})
    a=r["historical_learning_audit"]["dependent_stack_audit"]
    assert a["oof_examples"]==397 and a["stack_selected_trades"]==0
    assert "dependent_stack_requires_independent_net_edge_not_just_interlinking" in r["needs"]
    assert not a["execution_authorized"]


def test_logic_gate_audit_redundancy_and_no_promotion():
    from ict_smc_quant.internal_intelligence import optimization_needs_check
    r=optimization_needs_check({"cells":[]},{"variants":{}})
    a=r["historical_learning_audit"]["logic_gate_audit"]
    assert a["matched_fills"]==354 and a["pd_or_ote_redundant"] and not a["holdout_accessed"]
    assert "pd_or_ote_is_duplicate_evidence" in r["needs"] and "logic_gate_confluence_no_cost_adjusted_edge" in r["needs"]


def test_stage3_tail_stress_audit_in_existing_hcidm_report():
    from ict_smc_quant.internal_intelligence import optimization_needs_check
    r=optimization_needs_check({"cells":[]},{"variants":{}})
    a=r["historical_learning_audit"]["stage3_drawdown_stress_audit"]
    assert a["replications"]==40000 and not a["execution_authorized"]
    assert a["paths"]["12"]["block_p99"]>a["paths"]["12"]["shuffle_p99"]
    assert "historical_drawdown_tail_stress_unqualified" in r["needs"]

def test_london_orb_locked_result_reported_without_promotion():
    from ict_smc_quant.internal_intelligence import optimization_needs_check
    r=optimization_needs_check({"cells":[]},{"variants":{}})
    a=r["historical_learning_audit"]["eurusd_london_orb_locked_audit"]
    assert a["locked_trades"]==127 and a["net_expectancy_bps"]<0
    assert a["gross_expectancy_bps"]<0 and not a["qualified"] and not a["execution_authorized"]
    assert not a["actual_bid_ask_verified"] and not a["promotion_allowed"]
    assert "eurusd_london_orb_locked_cost_adjusted_edge_unqualified" in r["needs"]


def test_covariance_stress_is_linked_to_training_scope_and_cannot_see_holdout():
    split=T+timedelta(days=32)
    end=split+timedelta(days=3)
    training=bars(80)
    holdout=[replace(b,timestamp=b.timestamp+timedelta(days=33),
                      received_at=b.received_at+timedelta(days=33)) for b in bars(80)]
    before=evaluate_session_matrix(training,start=T,split=split,end=end)
    after=evaluate_session_matrix(training+holdout,start=T,split=split,end=end)
    a=before["selection_bias_diagnostic"]["covariance_stress"]
    z=after["selection_bias_diagnostic"]["covariance_stress"]
    assert a==z
    assert a["observations"]==32 and a["paths"]==15
    assert a["training_only"] is True and a["market_coverage_verified"] is False
    assert a["period"]==[T.isoformat(),split.isoformat()]
    assert a["cost_bps"]==12 and a["funding_included"] is False
    assert a["instrument"]=="X" and a["venue"]=="SIM"
    assert a["execution_authorized"] is False


def test_session_scorecard_propagates_conservative_kelly_and_does_not_authorize():
    from math import log1p
    from ict_smc_quant.session_matrix import _metric
    start=datetime(2026,1,5,tzinfo=UTC)
    rows=[(start+timedelta(weeks=i,minutes=j),log1p(r)+.0012,{})
          for i in range(8) for j,r in enumerate([.02,-.01]*4)]
    r=_metric(rows,start,start+timedelta(weeks=8),12)
    assert r["kelly_week_blocks"]==8
    assert r["weekly_block_net_expectancy_lower"]==pytest.approx(.005)
    assert r["conservative_quarter_kelly_diagnostic"]==pytest.approx(.005)
    assert r["kelly_uncertainty_status"]=="positive_sensitivity_diagnostic_only"
    assert r["execution_authorized"] is False
