import pytest

from ict_smc_quant.telemetry import TelemetryStore, stable_account_id
from ict_smc_quant.self_improvement import (
    EvaluationEvidence, GateConfig, ImprovementStage, SelfReengineeringPipeline,
)

BASELINE_SHA = "a" * 64


def pipeline():
    return SelfReengineeringPipeline(
        BASELINE_SHA, "ict-smc-baseline-v2.2.0",
        GateConfig(minimum_trades=100, minimum_walk_forward_folds=5,
                   maximum_overfit_gap=0.20),
    )


def candidate(p=None):
    p = p or pipeline()
    return p.propose(
        {"ema_fast_period": 12, "minimum_evidence_score": 65},
        "Test a bounded challenger against the protected baseline",
        "research-runner",
    )


def evidence(**overrides):
    data = dict(
        trade_count=250, walk_forward_folds=6,
        candidate_net_expectancy_r=0.18, baseline_net_expectancy_r=0.12,
        candidate_max_drawdown_pct=8.0, baseline_max_drawdown_pct=9.0,
        overfit_gap=0.08, costs_included=True, leakage_detected=False,
        risk_invariants_passed=True, slippage_stress_passed=True,
        evidence_ref="run://walk-forward/2026-12-25/001",
    )
    data.update(overrides)
    return EvaluationEvidence(**data)


def take_to_stress(p, c):
    p.record_shadow_test(c.candidate_id, True, "ci", "run://shadow/001")
    p.record_walk_forward(c.candidate_id, evidence(), "validator")
    p.record_stress_test(c.candidate_id, True, "validator", "run://stress/001")


def test_proposal_is_deterministic_and_baseline_is_immutable():
    p = pipeline()
    a, b = candidate(p), candidate(p)
    assert a.candidate_id == b.candidate_id
    assert p.protected_baseline_sha256 == BASELINE_SHA
    assert p.status()["active_challenger_id"] is None


def test_only_one_or_two_whitelisted_non_risk_parameters_allowed():
    p = pipeline()
    with pytest.raises(ValueError):
        p.propose({"ema_fast_period": 10, "ema_slow_period": 20,
                   "atr_period": 14}, "too broad", "researcher")
    with pytest.raises(ValueError):
        p.propose({"risk_fraction": 0.02}, "risk edit", "researcher")
    with pytest.raises(ValueError):
        p.propose({"leverage": 10}, "leverage edit", "researcher")
    with pytest.raises(ValueError):
        p.propose({"ema_fast_period": 10}, "forbidden domain", "researcher",
                  forbidden_domains=("risk_governor",))


def test_stages_cannot_be_skipped_and_no_automatic_promotion():
    p = pipeline()
    c = candidate(p)
    with pytest.raises(ValueError):
        p.record_walk_forward(c.candidate_id, evidence(), "validator")
    take_to_stress(p, c)
    assert p.records[c.candidate_id].stage == ImprovementStage.STRESS_TESTED
    assert p.active_candidate_id is None
    with pytest.raises(ValueError):
        p.promote(c.candidate_id, "automation")


def test_full_gated_promotion_requires_explicit_approval():
    p = pipeline()
    c = candidate(p)
    take_to_stress(p, c)
    p.approve(c.candidate_id, "human-reviewer", "approval://ticket/123")
    assert p.promote(c.candidate_id, "release-manager") == ImprovementStage.PROMOTED
    assert p.active_candidate_id == c.candidate_id
    assert p.protected_baseline_sha256 == BASELINE_SHA
    assert p.status()["live_trading_enabled"] is False


@pytest.mark.parametrize("changes", [
    {"trade_count": 20},
    {"walk_forward_folds": 2},
    {"costs_included": False},
    {"leakage_detected": True},
    {"overfit_gap": 0.5},
    {"candidate_net_expectancy_r": 0.01},
    {"candidate_max_drawdown_pct": 12.0},
])
def test_weak_or_leaky_candidate_is_rejected(changes):
    p = pipeline()
    c = candidate(p)
    p.record_shadow_test(c.candidate_id, True, "ci", "run://shadow/002")
    assert p.record_walk_forward(c.candidate_id, evidence(**changes), "validator") == ImprovementStage.REJECTED
    with pytest.raises(ValueError):
        p.approve(c.candidate_id, "reviewer", "approval://no")


def test_failed_risk_or_slippage_stress_rejects_candidate():
    p = pipeline()
    c = candidate(p)
    p.record_shadow_test(c.candidate_id, True, "ci", "run://shadow/003")
    p.record_walk_forward(c.candidate_id, evidence(risk_invariants_passed=False), "validator")
    # The failed invariant is a hard rejection during walk-forward/stress evaluation.
    assert p.records[c.candidate_id].stage == ImprovementStage.WALK_FORWARD_VALIDATED
    assert p.record_stress_test(c.candidate_id, True, "validator", "run://stress/fail") == ImprovementStage.REJECTED


def test_rollback_deactivates_challenger_and_preserves_baseline():
    p = pipeline()
    c = candidate(p)
    take_to_stress(p, c)
    p.approve(c.candidate_id, "reviewer", "approval://ticket/124")
    p.promote(c.candidate_id, "release-manager")
    assert p.rollback("operator", "performance drift") is None
    assert p.records[c.candidate_id].stage == ImprovementStage.ROLLED_BACK
    assert p.protected_baseline_sha256 == BASELINE_SHA


def test_audit_log_is_sequenced_and_references_evidence():
    p = pipeline()
    c = candidate(p)
    take_to_stress(p, c)
    assert [e.sequence for e in p.audit_log] == list(range(1, len(p.audit_log) + 1))
    assert all(e.candidate_id == c.candidate_id for e in p.audit_log)



def test_self_improvement_observes_measured_broker_telemetry(tmp_path):
    store = TelemetryStore(tmp_path / "telemetry.sqlite3")
    snapshot = {
        "terminal": "MT5", "server": "Demo-Server", "login": "123456",
        "broker_company": "Demo Broker", "currency": "USD", "is_demo": True,
        "balance": 1000, "equity": 1010, "free_margin": 900, "leverage": 100,
        "observed_at_utc": "2026-12-25T00:00:00+00:00",
    }
    store.record_account_snapshot(snapshot, {"state": "healthy"})
    trade = {
        "terminal": "MT5", "server": "Demo-Server", "login": "123456",
        "broker_company": "Demo Broker", "currency": "USD", "ticket": "5001",
        "instrument": "EURUSD", "direction": "long",
        "closed_at_utc": "2026-12-25T01:00:00+00:00", "volume": 0.1,
        "gross_pnl": 15.0, "commission": -1.0, "swap": 0.0,
        "costs_complete": False, "strategy_id": "ict-baseline-v1",
    }
    store.record_closed_trade(trade)
    account_id = stable_account_id("MT5", "Demo-Server", "123456")
    p = pipeline()
    observation = p.observe_telemetry(
        store, account_id, 1000, "telemetry-monitor", "ict-baseline-v1"
    )
    assert observation["source"] == "PERSISTED_BROKER_TELEMETRY"
    assert observation["performance"]["trade_count"] == 1
    assert "incomplete_transaction_cost_coverage" in observation["research_flags"]
    assert observation["performance"]["net_pnl"] == 14.0
    assert p.status()["candidate_count"] == 0
    assert p.audit_log[-1].stage == ImprovementStage.OBSERVED
