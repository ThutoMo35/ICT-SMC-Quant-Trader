"""Causal attribution of actual simulated outcomes, not broker fills."""
from dataclasses import replace
from datetime import timedelta
import hashlib,json
import pytest

from ict_smc_quant.order_simulation import Quote
from ict_smc_quant.continuous_learning import learn
from test_unified_runtime import T,STEP,SEC,runtime,cycle,candles,terms,estimate


def model(version, trained=T-STEP):
    return lambda bars,now:[replace(estimate(terms("buy"),now),version=version,trained_through=trained)]


def advance(rt):
    # Explicit trusted simulation account source; do not bypass snapshot freshness.
    rt.book._account_source=lambda:replace(rt.book.snapshot,observed_at=T+STEP)
    rt.book.reconcile(T+STEP)


def resolve(rt, at):
    rt.on_quote(Quote(at+SEC,98.9,99))
    return rt.on_quote(Quote(at+2*SEC,104,104.1))


def test_model_upgrade_does_not_reuse_old_case_or_pool_outcome():
    rt=runtime()
    first=cycle(rt,forecast=model("v1"))
    assert first["status"]=="paper_pending"
    resolve(rt,T)
    advance(rt)
    later=cycle(rt,bars=candles(at=T+STEP),at=T+STEP,forecast=model("v2"))
    assert later["status"]=="paper_pending" and later["case_memory"]["count"]==0
    end=resolve(rt,T+STEP)
    assert len(end["groups"])==2
    assert rt.outcomes[0].model_version!=rt.outcomes[1].model_version


def test_receipt_binds_actual_simulation_fill_exit_and_version():
    rt=runtime()
    decision=cycle(rt,forecast=model("v1",T-STEP))["paper_decision_receipt"]
    assert decision["model_members"][0]["version"]=="v1"
    assert decision["strategy"]=="ict_smc" and decision["execution_authorized"] is False
    assert decision["evidence_mode"]=="PAPER_SIMULATION"
    assert len(decision["primary_bars_sha256"])==64 and len(decision["python_source_sha256"])==64
    original=decision["receipt_id"]
    decision["model_members"][0]["version"]="tampered"
    result=resolve(rt,T)
    outcome=result["paper_outcome_receipts"][0]
    assert outcome["decision_receipt_id"]==original
    assert outcome["simulated_entry_price"]==99 and outcome["simulated_exit_price"]==103
    assert outcome["net_pnl"]==39 and outcome["reported_round_trip_cost"]==1
    assert outcome["actual_broker_fill_verified"] is False and outcome["execution_authorized"] is False
    assert outcome["receipt_id"]==rt.outcomes[0].observation_id
    assert rt.paper_decision_receipts[0]["model_members"][0]["version"]=="v1"
    assert rt.paper_outcome_receipts[0]["receipt_id"]==outcome["receipt_id"]
    for r in (rt.paper_decision_receipts[0],rt.paper_outcome_receipts[0]):
        body=dict(r);key=body.pop("receipt_id")
        assert hashlib.sha256(json.dumps(body,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()==key


def test_changed_training_cutoff_and_cost_policy_do_not_share_memory():
    for change in ("training","cost"):
        rt=runtime()
        cycle(rt,forecast=model("same"))
        resolve(rt,T)
        advance(rt)
        cfg={"cost_bps":7} if change=="cost" else {}
        train=T if change=="training" else T-STEP
        result=cycle(rt,bars=candles(at=T+STEP),at=T+STEP,forecast=model("same",train),**cfg)
        assert result["case_memory"]["count"]==0
        end=resolve(rt,T+STEP)
        assert len(end["groups"])==2


def test_unchanged_identity_retrieves_previous_matured_case():
    rt=runtime()
    cycle(rt,forecast=model("same"))
    resolve(rt,T)
    advance(rt)
    later=cycle(rt,bars=candles(at=T+STEP),at=T+STEP,forecast=model("same"))
    assert later["case_memory"]["count"]==1
    end=resolve(rt,T+STEP)
    assert len(end["groups"])==1 and end["groups"][0]["n"]==2


def test_evidence_mode_and_cohort_isolate_learning_and_receipts():
    from ict_smc_quant.unified_runtime import UnifiedRuntime
    results=[]
    for mode,cohort in [("HISTORICAL_REPLAY","locked-dev"),("HYBRID_FORWARD","cohort-one"),("HYBRID_FORWARD","cohort-two")]:
        base=runtime()
        rt=UnifiedRuntime(base.book,"X","SIM",quote_currency="USD",account_currency="USD",
                          max_spread=.2,round_trip_cost=1,evidence_mode=mode,cohort_id=cohort)
        decision=cycle(rt,forecast=model("same"))["paper_decision_receipt"]
        result=resolve(rt,T)["paper_outcome_receipts"][0]
        assert result["evidence_mode"]==mode and result["cohort_id"]==cohort
        assert result["decision_receipt_id"]==decision["receipt_id"]
        assert result["actual_broker_fill_verified"] is False
        results.extend(rt.outcomes)
    assert len({o.observation_id for o in results})==3
    assert len(learn(results,T+2*SEC)["groups"])==3


def test_rejected_or_cancelled_decision_no_invented_outcome():
    rt=runtime(killed=True)
    r=cycle(rt,forecast=model("same"))
    assert r["status"]=="risk_rejected" and not rt.paper_decision_receipts
    rt=runtime()
    r=cycle(rt,forecast=model("same"))
    assert r["status"]=="paper_pending" and r["trace"]["decision_receipt_id"]==r["paper_decision_receipt"]["receipt_id"]
    # Pending intent expires without an executable fill; never score it.
    out=rt.on_quote(Quote(T+timedelta(minutes=1),98.9,99))
    assert not out["paper_outcome_receipts"] and not rt.outcomes and not rt.issued
    assert rt.engine.events[-1].state=="expired"


@pytest.mark.parametrize("change",[{"setup_type":"different"},{"side":"sell"},{"horizon_bars":1},{"evidence_mode":"HISTORICAL_REPLAY"},{"configuration_id":"different"}])
def test_case_memory_rejects_inconsistent_outcome_binding(change):
    from test_case_memory import KEY,VECTOR,observation
    from ict_smc_quant.case_memory import CaseMemory
    with pytest.raises(ValueError,match="inconsistent case"):
        CaseMemory().remember(KEY,VECTOR,replace(observation(1,.01),**change))


def test_standalone_strategy_filter_is_bound_to_distinct_paper_outcome():
    rt=runtime()
    cycle(rt,forecast=model("same"))
    resolve(rt,T)
    advance(rt)
    r=cycle(rt,bars=candles(at=T+STEP),at=T+STEP,forecast=model("same"),strategy_rule="crt")
    assert r["status"]=="paper_pending" and r["case_memory"]["count"]==0
    assert r["paper_decision_receipt"]["strategy"]=="ict_smc+crt"
    end=resolve(rt,T+STEP)
    assert {g["strategy"] for g in end["groups"]}=={"ict_smc","ict_smc+crt"}
    assert end["paper_outcome_receipts"][0]["strategy"]=="ict_smc+crt"


def test_missing_attribution_does_not_prevent_existing_protective_exit():
    rt=runtime()
    cycle(rt,forecast=model("same"))
    rt.on_quote(Quote(T+SEC,98.9,99))
    rt._paper_fills.clear()  # deliberately simulate missing attribution evidence
    out=rt.on_quote(Quote(T+2*SEC,96,96.1))
    assert rt.engine.events[-1].state=="stop_exit"
    assert rt.book.snapshot.reserved_loss==0
    assert out["unmatched_paper_outcome_events"]==1
    assert not out["paper_outcome_receipts"] and not rt.outcomes
