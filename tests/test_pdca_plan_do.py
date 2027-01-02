"""PDCA Plan/Do is a bound cohort of the real local paper runtime."""
from copy import deepcopy
from datetime import timedelta
import sqlite3

import pytest

from ict_smc_quant import pdca
from ict_smc_quant.telemetry import TelemetryStore
from ict_smc_quant.unified_runtime import UnifiedRuntime
from test_paper_ledger import with_store
from test_paper_receipt_attribution import model,resolve
from test_unified_runtime import T,STEP,SEC,cycle,runtime,forbidden,candles


def plan_fixture(tmp_path,**changes):
    # A synthetic, separate development fixture defines the known configuration
    # contract. It is not prospective market evidence or a performance claim.
    reference=TelemetryStore(tmp_path/"reference.sqlite")
    r=cycle(with_store(reference),forecast=model("v1"))
    coverage=r["paper_cycle_receipt"]
    d=r["paper_decision_receipt"]
    params=dict(scope={k:coverage[k] for k in pdca.SCOPE},
                configuration_id=d["configuration_id"],model_version=d["model_version"],
                python_source_sha256=d["python_source_sha256"],
                training_cutoff=T-STEP,decision_start=T,decision_end=T+STEP,
                settle_by=T+2*STEP,baseline_ref="a"*64,minimum_closed=100,
                minimum_expectancy_bps=1.0)
    params.update(changes)
    return pdca.make_plan(**params)


def test_plan_do_real_runtime_receipts_persist_and_restart(tmp_path):
    plan=plan_fixture(tmp_path)
    store=TelemetryStore(tmp_path/"pdca.sqlite")
    assert store.register_pdca_plan(plan)
    assert not store.register_pdca_plan(plan)
    rt=with_store(store,cohort=plan["plan_id"])
    result=cycle(rt,forecast=model("v1"))
    assert result["status"]=="paper_pending",result
    assert result["paper_cycle_receipt"]["cohort_id"]==plan["plan_id"]
    assert result["paper_decision_receipt"]["cohort_id"]==plan["plan_id"]
    out=resolve(rt,T)["paper_outcome_receipts"][0]
    reopened=TelemetryStore(store.path)
    assert reopened.pdca_plan(plan["plan_id"])==plan
    assert out["cohort_id"]==plan["plan_id"]
    assert reopened.paper_performance()["groups"][0]["closed_count"]==1
    assert reopened.paper_decision_coverage()["attempt_count"]==1
    assert not out["execution_authorized"] and not plan["promotion_authorized"]


def test_missing_or_tampered_plan_refused_before_runtime(tmp_path):
    plan=plan_fixture(tmp_path)
    store=TelemetryStore(tmp_path/"pdca.sqlite")
    with pytest.raises(ValueError,match="not registered"):
        with_store(store,cohort=plan["plan_id"])
    with pytest.raises(ValueError,match="durable telemetry"):
        base=runtime()
        UnifiedRuntime(base.book,"X","SIM",quote_currency="USD",account_currency="USD",
                       max_spread=.2,round_trip_cost=1,cohort_id=plan["plan_id"])
    store.register_pdca_plan(plan)
    with sqlite3.connect(store.path) as db:
        db.execute("UPDATE pdca_plans SET plan_json='{}'")
    with pytest.raises(ValueError):
        with_store(store,cohort=plan["plan_id"])


@pytest.mark.parametrize("change",[{"minimum_closed":True},{"minimum_expectancy_bps":float("nan")},
                                  {"training_cutoff":T},{"decision_end":T}])
def test_invalid_plan_rejected(tmp_path,change):
    with pytest.raises(ValueError):
        plan_fixture(tmp_path,**change)


def test_model_mismatch_or_policy_mismatch_cannot_reserve(tmp_path):
    plan=plan_fixture(tmp_path)
    store=TelemetryStore(tmp_path/"pdca.sqlite")
    store.register_pdca_plan(plan)
    rt=with_store(store,cohort=plan["plan_id"])
    r=cycle(rt,forecast=model("other"))
    assert r["status"]=="abstain"
    assert r["trace"]["reason"]=="pdca_plan_mismatch"
    assert rt.book.snapshot.reserved_loss==0 and not rt.issued
    assert store.paper_performance()["decision_count"]==0
    rt=with_store(store,cohort=plan["plan_id"])
    r=cycle(rt,forecast=forbidden,cost_bps=7)
    assert r["status"]=="abstain" and r["trace"]["reason"]=="pdca_plan_mismatch"
    assert rt.book.snapshot.reserved_loss==0


def test_no_setup_is_durable_do_not_fabricated_profit(tmp_path):
    plan=plan_fixture(tmp_path)
    store=TelemetryStore(tmp_path/"pdca.sqlite")
    store.register_pdca_plan(plan)
    rt=with_store(store,cohort=plan["plan_id"])
    r=cycle(rt,bars=candles(None),forecast=forbidden)
    assert r["trace"]["reason"]=="no_setup"
    assert r["paper_cycle_receipt"]["cohort_id"]==plan["plan_id"]
    assert store.paper_performance()["decision_count"]==0
    assert store.paper_decision_coverage()["attempt_count"]==1


def test_window_is_not_extendable_and_risk_remains_independent(tmp_path):
    plan=plan_fixture(tmp_path)
    store=TelemetryStore(tmp_path/"pdca.sqlite")
    store.register_pdca_plan(plan)
    rt=with_store(store,cohort=plan["plan_id"])
    with pytest.raises(ValueError,match="outside frozen plan"):
        cycle(rt,at=T+STEP,bars=candles(at=T+STEP),forecast=forbidden)
    # A different runtime risk policy is not the plan. No new exposure.
    base=runtime(killed=True)
    blocked=UnifiedRuntime(base.book,"X","SIM",quote_currency="USD",account_currency="USD",
                           max_spread=.2,round_trip_cost=1,cohort_id=plan["plan_id"],telemetry=store)
    r=cycle(blocked,forecast=model("v1"))
    assert r["status"]!="paper_pending"
    assert blocked.book.snapshot.reserved_loss==0


def test_past_prospective_plan_cannot_be_backdated(tmp_path):
    plan=plan_fixture(tmp_path)
    params={k:v for k,v in plan.items() if k not in ("plan_id","schema","kind","execution_authorized","promotion_authorized")}
    params["scope"]=dict(params["scope"],evidence_mode="PROSPECTIVE_PAPER")
    prospective=pdca.make_plan(**params)
    with pytest.raises(ValueError,match="must precede"):
        TelemetryStore(tmp_path/"prospective.sqlite").register_pdca_plan(prospective)


def test_plan_corruption_prevents_evidence_review_but_legacy_unchanged(tmp_path):
    plan=plan_fixture(tmp_path)
    store=TelemetryStore(tmp_path/"pdca.sqlite")
    store.register_pdca_plan(plan)
    rt=with_store(store,cohort=plan["plan_id"])
    cycle(rt,forecast=model("v1"))
    resolve(rt,T)
    assert store.paper_performance()["decision_count"]==1
    with sqlite3.connect(store.path) as db:
        db.execute("UPDATE pdca_plans SET plan_json='{}'")
    with pytest.raises(ValueError):
        store.paper_performance()
    with pytest.raises(ValueError):
        store.paper_decision_coverage()
