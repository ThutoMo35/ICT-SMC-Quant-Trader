"""Act consumes verified local Check evidence, not supplied P&L or model approval."""
from datetime import timedelta
import json
import sqlite3

import pytest

from ict_smc_quant import paper_attribution as paper
from ict_smc_quant.order_simulation import Quote
from ict_smc_quant.telemetry import TelemetryStore
from test_pdca_check import paired_plans, run_trade
from test_paper_ledger import with_store
from test_self_improvement import pipeline
from test_unified_runtime import T, STEP, SEC, cycle, candles, forbidden


def test_failed_check_becomes_persistent_recovery_not_promotion(tmp_path):
    store, base, candidate = paired_plans(tmp_path)
    for plan in (base, candidate):
        run_trade(store, plan)
    check = store.check_pdca_plan(candidate["plan_id"], as_of=T+2*STEP)
    p = pipeline()
    act = p.observe_pdca_check(store, candidate["plan_id"], check["check_id"], actor="reviewer")
    assert act["action"] == "investigate_underperformance"
    assert act["check_id"] == check["check_id"]
    assert act["plan_id"] == candidate["plan_id"]
    assert act["check_status"] == "descriptive_threshold_not_met"
    assert act["fresh_development_required"]
    assert not any(act[k] for k in ("promotion_authorized", "execution_authorized", "holdout_reuse_authorized"))
    assert p.active_candidate_id is None and not p.records
    assert p.audit_log[-1].evidence_ref == act["act_id"]
    # An identical observation at another review time creates no duplicate work.
    other = store.check_pdca_plan(candidate["plan_id"], as_of=T+3*STEP)
    reopened = TelemetryStore(store.path)
    assert pipeline().observe_pdca_check(reopened,candidate["plan_id"],other["check_id"],actor="restart")==act
    assert reopened.pdca_actions(candidate["plan_id"]) == [act]
    p.observe_pdca_check(reopened,candidate["plan_id"],other["check_id"],actor="retry")
    assert len(p.audit_log)==1


@pytest.mark.parametrize("scenario,expected",[
    ("empty","recover_evidence"),
    ("no_trade","investigate_no_trade"),
    ("insufficient","extend_fresh_research"),
    ("unmatched","recover_evidence"),
    ("positive","independent_validation_required"),
])
def test_act_distinguishes_check_outcomes(tmp_path,scenario,expected):
    store,base,candidate=paired_plans(tmp_path,minimum=2 if scenario=="insufficient" else 1)
    if scenario=="no_trade":
        cycle(with_store(store,cohort=candidate["plan_id"]),bars=candles(None),forecast=forbidden)
    elif scenario=="insufficient":
        for plan in (base,candidate):
            run_trade(store,plan)
    elif scenario=="unmatched":
        run_trade(store,candidate)
    elif scenario=="positive":
        rt=run_trade(store,base,resolve_trade=False)
        rt.on_quote(Quote(T+SEC,98.9,99))
        rt.on_quote(Quote(T+2*SEC,95.9,96))
        run_trade(store,candidate)
    check=store.check_pdca_plan(candidate["plan_id"],as_of=T+2*STEP)
    act=pipeline().observe_pdca_check(store,candidate["plan_id"],check["check_id"],actor="reviewer")
    assert act["action"]==expected
    assert act["candidate_evidence_sha256"]==check["candidate_evidence_sha256"]
    assert act["decision_basis"]=="historical_local_simulation_only"
    assert not act["promotion_authorized"] and not act["execution_authorized"]


def test_early_check_and_changed_evidence_require_new_check(tmp_path):
    store, base, candidate=paired_plans(tmp_path)
    early=store.check_pdca_plan(candidate["plan_id"],as_of=T)
    with pytest.raises(ValueError,match="stale"):
        pipeline().observe_pdca_check(store,candidate["plan_id"],early["check_id"],actor="reviewer")
    empty=store.check_pdca_plan(candidate["plan_id"],as_of=T+2*STEP)
    run_trade(store,candidate)
    with pytest.raises(ValueError,match="stale"):
        pipeline().observe_pdca_check(store,candidate["plan_id"],empty["check_id"],actor="reviewer")
    assert store.pdca_actions(candidate["plan_id"])==[]


def test_forged_resealed_check_cannot_create_action(tmp_path):
    store,base,candidate=paired_plans(tmp_path)
    check=store.check_pdca_plan(candidate["plan_id"],as_of=T+2*STEP)
    body={k:v for k,v in check.items() if k!="check_id"}
    body["status"]="no_candidate_trades"
    altered=dict(body,check_id=paper.digest(body))
    with sqlite3.connect(store.path) as db:
        db.execute("INSERT INTO pdca_checks VALUES (?,?,?)",
                   (altered["check_id"],candidate["plan_id"],paper.canonical(altered)))
    with pytest.raises(ValueError,match="stale"):
        pipeline().observe_pdca_check(store,candidate["plan_id"],altered["check_id"],actor="reviewer")
    assert store.pdca_actions(candidate["plan_id"])==[]


def test_absent_or_cross_plan_check_rejected(tmp_path):
    store,base,candidate=paired_plans(tmp_path)
    check=store.check_pdca_plan(base["plan_id"],as_of=T+2*STEP)
    for key in (check["check_id"],"f"*64):
        with pytest.raises(ValueError,match="registered Check"):
            pipeline().observe_pdca_check(store,candidate["plan_id"],key,actor="reviewer")


def test_action_tamper_cannot_be_reused(tmp_path):
    store,base,candidate=paired_plans(tmp_path)
    check=store.check_pdca_plan(candidate["plan_id"],as_of=T+2*STEP)
    act=pipeline().observe_pdca_check(store,candidate["plan_id"],check["check_id"],actor="reviewer")
    act["action"]="approve"
    with sqlite3.connect(store.path) as db:
        db.execute("UPDATE pdca_actions SET act_json=?",(paper.canonical(act),))
    with pytest.raises(ValueError,match="integrity"):
        store.pdca_actions(candidate["plan_id"])
    with pytest.raises(ValueError,match="integrity"):
        pipeline().observe_pdca_check(store,candidate["plan_id"],check["check_id"],actor="reviewer")


def test_concurrent_identical_act_requests_collapse(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    store,base,candidate=paired_plans(tmp_path)
    check=store.check_pdca_plan(candidate["plan_id"],as_of=T+2*STEP)
    with ThreadPoolExecutor(max_workers=6) as pool:
        actions=list(pool.map(lambda i:pipeline().observe_pdca_check(
            TelemetryStore(store.path),candidate["plan_id"],check["check_id"],actor=f"worker-{i}"),range(6)))
    assert all(a==actions[0] for a in actions)
    assert store.pdca_actions(candidate["plan_id"])==[actions[0]]


def test_historical_action_does_not_resolve_later_evidence(tmp_path):
    store,base,candidate=paired_plans(tmp_path)
    initial=store.check_pdca_plan(candidate["plan_id"],as_of=T+2*STEP)
    p=pipeline()
    old=p.observe_pdca_check(store,candidate["plan_id"],initial["check_id"],actor="reviewer")
    run_trade(store,candidate)
    with pytest.raises(ValueError,match="stale"):
        p.observe_pdca_check(store,candidate["plan_id"],initial["check_id"],actor="reviewer")
    new=store.check_pdca_plan(candidate["plan_id"],as_of=T+2*STEP)
    action=p.observe_pdca_check(store,candidate["plan_id"],new["check_id"],actor="reviewer")
    assert old["act_id"]!=action["act_id"]
    assert {a["act_id"] for a in store.pdca_actions(candidate["plan_id"])}=={old["act_id"],action["act_id"]}
    assert not p.records and p.active_candidate_id is None


def test_invalid_actor_and_report_bounds(tmp_path):
    store,base,candidate=paired_plans(tmp_path)
    check=store.check_pdca_plan(candidate["plan_id"],as_of=T+2*STEP)
    for actor in ("", None, "x"*129):
        with pytest.raises(ValueError,match="reviewer identity"):
            pipeline().observe_pdca_check(store,candidate["plan_id"],check["check_id"],actor=actor)
    assert store.pdca_actions(candidate["plan_id"])==[]
    with pytest.raises(ValueError,match="bound"):
        store.pdca_actions(candidate["plan_id"],bound=True)
