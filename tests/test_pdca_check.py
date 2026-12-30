"""Real local runtime receipt checks; no claims about executable edge."""
from datetime import timedelta
import json
import sqlite3

import pytest

from ict_smc_quant import pdca
from ict_smc_quant.order_simulation import Quote
from ict_smc_quant.telemetry import TelemetryStore
from test_pdca_plan_do import plan_fixture
from test_paper_ledger import with_store
from test_paper_receipt_attribution import model,resolve
from test_unified_runtime import T,STEP,SEC,cycle,candles,forbidden


def paired_plans(tmp_path, *, minimum=1, **candidate_changes):
    baseline=plan_fixture(tmp_path/"base",minimum_closed=minimum)
    candidate=plan_fixture(tmp_path/"candidate",minimum_closed=minimum,
        baseline_ref=baseline["plan_id"][len(pdca.PREFIX):],**candidate_changes)
    store=TelemetryStore(tmp_path/"ledger.sqlite")
    for p in (baseline,candidate):
        store.register_pdca_plan(p)
    return store,baseline,candidate


def run_trade(store,plan,*,resolve_trade=True):
    rt=with_store(store,cohort=plan["plan_id"])
    r=cycle(rt,forecast=model("v1"))
    assert r["status"]=="paper_pending"
    if resolve_trade:
        resolve(rt,T)
    return rt


def test_check_uses_actual_receipts_and_durable_idempotent_receipt(tmp_path):
    store,base,candidate=paired_plans(tmp_path)
    for plan in (base,candidate):
        run_trade(store,plan)
    check=store.check_pdca_plan(candidate["plan_id"],as_of=T+2*STEP)
    assert check["status"]=="descriptive_threshold_not_met" # identical benchmark
    assert check["paired_closed_count"]==1
    assert check["paired_delta_entry_equity_bps"]==0
    assert check["candidate"]["expectancy_entry_equity_bps"]==pytest.approx(39)
    assert not check["promotion_authorized"] and not check["execution_authorized"]
    assert check["statistical_qualification"]=="unverified"
    reopened=TelemetryStore(store.path)
    assert reopened.check_pdca_plan(candidate["plan_id"],as_of=T+2*STEP)==check
    assert reopened.pdca_checks(candidate["plan_id"])==[check]


def test_early_and_empty_check_are_distinct(tmp_path):
    store,base,candidate=paired_plans(tmp_path)
    assert store.check_pdca_plan(candidate["plan_id"],as_of=T)["status"]=="awaiting_settlement_window"
    result=store.check_pdca_plan(candidate["plan_id"],as_of=T+2*STEP)
    assert result["status"]=="no_attempt_evidence"
    assert result["candidate"]["expectancy_entry_equity_bps"] is None


def test_no_trade_is_not_loss_win_or_same_as_missing_attempt(tmp_path):
    store,base,candidate=paired_plans(tmp_path)
    rt=with_store(store,cohort=candidate["plan_id"])
    cycle(rt,bars=candles(None),forecast=forbidden)
    r=store.check_pdca_plan(candidate["plan_id"],as_of=T+2*STEP)
    assert r["status"]=="no_candidate_trades"
    assert r["candidate"]["no_entry_count"]==1
    assert r["candidate"]["cycle_reason_counts"]=={"no_setup":1}
    assert r["candidate"]["closed_in_window"]==r["candidate"]["wins"]==r["candidate"]["losses"]==0
    assert r["candidate"]["expectancy_entry_equity_bps"] is None


def test_pending_and_late_exit_are_not_qualifying_results(tmp_path):
    store,base,candidate=paired_plans(tmp_path)
    rt=run_trade(store,candidate,resolve_trade=False)
    r=store.check_pdca_plan(candidate["plan_id"],as_of=T+2*STEP)
    assert r["status"]=="unresolved_candidate_evidence"
    assert r["candidate"]["unresolved_count"]==1
    rt.on_quote(Quote(T+SEC,98.9,99))
    rt.on_quote(Quote(T+3*STEP,104,104.1))
    r2=store.check_pdca_plan(candidate["plan_id"],as_of=T+3*STEP)
    assert r2["status"]=="unresolved_candidate_evidence"
    assert r2["candidate"]["late_outcome_count"]==1
    assert r2["candidate"]["expectancy_entry_equity_bps"] is None
    assert len(store.pdca_checks(candidate["plan_id"]))==2


def test_baseline_absent_has_explicit_status(tmp_path):
    candidate=plan_fixture(tmp_path/"candidate")
    store=TelemetryStore(tmp_path/"ledger.sqlite")
    store.register_pdca_plan(candidate)
    run_trade(store,candidate)
    r=store.check_pdca_plan(candidate["plan_id"],as_of=T+2*STEP)
    assert r["status"]=="baseline_unavailable"
    assert r["baseline"] is None and r["paired_delta_entry_equity_bps"] is None


def test_minimum_sample_not_qualified_even_with_positive_pnl(tmp_path):
    store,base,candidate=paired_plans(tmp_path,minimum=2)
    for p in (base,candidate):
        run_trade(store,p)
    r=store.check_pdca_plan(candidate["plan_id"],as_of=T+2*STEP)
    assert r["status"]=="insufficient_closed_sample"
    assert r["paired_closed_count"]==1 and r["paired_delta_entry_equity_bps"] is None


def test_unmatched_attempts_never_imputed_as_zero(tmp_path):
    store,base,candidate=paired_plans(tmp_path)
    run_trade(store,candidate)
    r=store.check_pdca_plan(candidate["plan_id"],as_of=T+2*STEP)
    assert r["status"]=="unmatched_attempt_evidence"
    assert r["paired_delta_entry_equity_bps"] is None


def test_future_receipt_or_changed_posthoc_plan_rejected(tmp_path):
    store,base,candidate=paired_plans(tmp_path)
    run_trade(store,candidate)
    with pytest.raises(ValueError,match="future PDCA outcome"):
        store.check_pdca_plan(candidate["plan_id"],as_of=T+SEC)
    with sqlite3.connect(store.path) as db:
        db.execute("UPDATE paper_cycles SET attempt_key='forged' WHERE decision_receipt_id IS NOT NULL")
    with pytest.raises(ValueError,match="index integrity"):
        store.check_pdca_plan(candidate["plan_id"],as_of=T+2*STEP)


def test_persisted_check_tamper_is_rejected(tmp_path):
    store,base,candidate=paired_plans(tmp_path)
    for p in (base,candidate):
        run_trade(store,p)
    r=store.check_pdca_plan(candidate["plan_id"],as_of=T+2*STEP)
    r["promotion_authorized"]=True
    with sqlite3.connect(store.path) as db:
        db.execute("UPDATE pdca_checks SET check_json=?",(json.dumps(r),))
    with pytest.raises(ValueError,match="integrity"):
        store.pdca_checks(candidate["plan_id"])


def test_different_window_is_not_a_matched_baseline(tmp_path):
    store,base,candidate=paired_plans(tmp_path,decision_end=T+2*STEP)
    for p in (base,candidate):
        run_trade(store,p)
    r=store.check_pdca_plan(candidate["plan_id"],as_of=T+2*STEP)
    assert r["status"]=="baseline_scope_mismatch"
    assert r["paired_delta_entry_equity_bps"] is None


def test_positive_descriptive_difference_is_not_economic_approval(tmp_path):
    store,base,candidate=paired_plans(tmp_path)
    # Deliberately synthetic differing post-entry quotes. Matching initial
    # bar hashes is not proof of a shared subsequent quote archive.
    rt=run_trade(store,base,resolve_trade=False)
    rt.on_quote(Quote(T+SEC,98.9,99))
    rt.on_quote(Quote(T+2*SEC,95.9,96))
    run_trade(store,candidate)
    r=store.check_pdca_plan(candidate["plan_id"],as_of=T+2*STEP)
    assert r["status"]=="descriptive_threshold_met"
    assert r["paired_delta_entry_equity_bps"]>0
    assert r["statistical_qualification"]=="unverified"
    assert not r["promotion_authorized"] and not r["actual_broker_fill_verified"]


def test_future_dated_check_refused(tmp_path):
    from datetime import datetime, timezone
    store,base,candidate=paired_plans(tmp_path)
    with pytest.raises(ValueError,match="future-dated"):
        store.check_pdca_plan(candidate["plan_id"],as_of=datetime.now(timezone.utc)+timedelta(days=1))
    assert store.pdca_checks(candidate["plan_id"])==[]


def test_unlinked_decision_cannot_qualify_after_coverage_corruption(tmp_path):
    store,base,candidate=paired_plans(tmp_path)
    run_trade(store,candidate)
    with sqlite3.connect(store.path) as db:
        db.execute("DELETE FROM paper_cycles")
    r=store.check_pdca_plan(candidate["plan_id"],as_of=T+2*STEP)
    # A standalone decision lacking a coverage link remains unresolved.
    assert r["status"]=="unresolved_candidate_evidence"
    assert r["candidate"]["unlinked_decision_count"]==1
    assert not r["promotion_authorized"]


def test_resealed_inconsistent_count_cannot_be_act_input(tmp_path):
    from ict_smc_quant import paper_attribution as paper
    store,base,candidate=paired_plans(tmp_path)
    for p in (base,candidate):
        run_trade(store,p)
    r=store.check_pdca_plan(candidate["plan_id"],as_of=T+2*STEP)
    body={k:v for k,v in r.items() if k!="check_id"}
    body["candidate"]["wins"]=999
    forged=dict(body,check_id=paper.digest(body))
    with pytest.raises(ValueError,match="inconsistent PDCA Check counts"):
        pdca.verify_check(candidate,forged)


@pytest.mark.parametrize("quote,reason",[
    (Quote(T+timedelta(seconds=61),98.9,99),"expiry"),
    (Quote(T+SEC,96.0,96.1),"invalidated"),
])
def test_new_entry_ledger_terminal_nonfill_is_not_unknown_or_loss(tmp_path,quote,reason):
    store,base,candidate=paired_plans(tmp_path)
    rt=run_trade(store,candidate,resolve_trade=False)
    rt.on_quote(quote)
    r=store.check_pdca_plan(candidate["plan_id"],as_of=T+2*STEP)
    c=r["candidate"]
    assert r["status"]=="no_candidate_trades"
    assert c["accepted_count"]==1 and c["unresolved_count"]==0
    assert c["expired_count"]+c["cancelled_count"]==1
    assert c["nonfill_reasons"]=={reason:1}
    assert c["losses"]==c["closed_in_window"]==0
    assert c["expectancy_entry_equity_bps"] is None
    assert not r["promotion_authorized"]
