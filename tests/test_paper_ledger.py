"""Local append-only paper evidence, deliberately no broker execution."""
from copy import deepcopy
from dataclasses import replace
import json
import sqlite3

import pytest

from ict_smc_quant import paper_attribution as paper
from ict_smc_quant.telemetry import TelemetryStore
from ict_smc_quant.unified_runtime import UnifiedRuntime
from ict_smc_quant.order_simulation import Quote
from test_unified_runtime import T, SEC, runtime, cycle
from test_paper_receipt_attribution import model, resolve


def with_store(store,mode="PAPER_SIMULATION",cohort="test"):
    base=runtime()
    return UnifiedRuntime(base.book,"X","SIM",quote_currency="USD",account_currency="USD",
                          max_spread=.2,round_trip_cost=1,evidence_mode=mode,cohort_id=cohort,telemetry=store)


def trade(store):
    rt=with_store(store)
    r=cycle(rt,forecast=model("v1"))
    assert r["status"]=="paper_pending",r["trace"]
    assert r["paper_decision_durable"]
    d=r["paper_decision_receipt"]
    out=resolve(rt,T)
    assert not out["paper_outcome_persistence_failures"]
    return rt,d,out["paper_outcome_receipts"][0]


def reseal(receipt,**changes):
    body={k:v for k,v in receipt.items() if k!="receipt_id"}
    return json.loads(paper.seal(dict(body,**changes)))


def test_restart_retains_exact_closed_receipts_and_prevents_duplicate_decision(tmp_path):
    path=tmp_path/"telemetry.sqlite"
    rt,d,o=trade(TelemetryStore(path))
    stored=TelemetryStore(path)
    assert stored.record_paper_decision(d) is False
    assert stored.record_paper_outcome(o) is False
    score=stored.paper_performance()
    assert score["decision_count"]==1 and score["execution_authorized"] is False
    g=score["groups"][0]
    assert g["closed_count"]==1 and g["unresolved_count"]==0
    assert g["net_pnl"]==39 and g["fixed_cost"]==1 and g["profit_factor"] is None
    assert g["profit_factor_status"]=="NO_LOSSES" and g["max_drawdown"] is None
    restarted=with_store(stored)
    r=cycle(restarted,forecast=model("v1"))
    assert r["status"]=="abstain" and r["trace"]["reason"]=="duplicate_paper_decision"
    assert restarted.book.snapshot.reserved_loss==0
    assert not restarted.outcomes and not restarted.issued
    assert stored.paper_performance()==score


def test_no_outcome_means_unresolved_not_loss_or_win(tmp_path):
    store=TelemetryStore(tmp_path/"ledger")
    rt=with_store(store)
    cycle(rt,forecast=model("v1"))
    g=store.paper_performance()["groups"][0]
    assert g["decision_count"]==g["unresolved_count"]==1 and g["closed_count"]==0
    assert g["net_pnl"] is None and g["win_rate"] is None


def test_exact_mode_and_cohort_separation(tmp_path):
    store=TelemetryStore(tmp_path/"ledger")
    trade(store)
    for mode,cohort in [("HISTORICAL_REPLAY","test"),("HYBRID_FORWARD","next"),("PAPER_SIMULATION","next")]:
        rt=with_store(store,mode,cohort)
        cycle(rt,forecast=model("v1"))
        resolve(rt,T)
    g=store.paper_performance()["groups"]
    assert len(g)==4 and all(x["closed_count"]==1 for x in g)
    with pytest.raises(ValueError,match="bound"):
        store.paper_performance(max_decisions=3)


def test_parent_and_component_verification(tmp_path):
    store=TelemetryStore(tmp_path/"ledger")
    _,d,o=trade(store)
    empty=TelemetryStore(tmp_path/"empty")
    with pytest.raises(ValueError,match="unknown paper decision"):
        empty.record_paper_outcome(o)
    tampered=deepcopy(d);tampered["entry_equity"]=float("nan")
    with pytest.raises(ValueError):store.record_paper_decision(tampered)
    for change in ({"net_pnl":40},{"strategy":"fake"},{"account_currency":"EUR"},{"simulated_exit_at":d["issued_at"]},
                   {"actual_broker_fill_verified":True},{"reported_round_trip_cost":0}):
        with pytest.raises(ValueError):
            store.record_paper_outcome(reseal(o,**change))
    assert store.paper_performance()["groups"][0]["net_pnl"]==39


def test_valid_but_conflicting_outcome_rejected(tmp_path):
    store=TelemetryStore(tmp_path/"ledger")
    _,d,o=trade(store)
    other=reseal(o,simulated_exit_at=(T+3*SEC).isoformat())
    paper.verify_outcome(other,d)
    with pytest.raises(ValueError,match="conflicting paper outcome"):
        store.record_paper_outcome(other)


def test_failed_decision_persistence_releases_only_simulation_reservation(tmp_path,monkeypatch):
    store=TelemetryStore(tmp_path/"ledger")
    rt=with_store(store)
    def fail(*_):raise sqlite3.OperationalError("disk unavailable")
    monkeypatch.setattr(store,"record_paper_decision",fail)
    r=cycle(rt,forecast=model("v1"))
    assert r["status"]=="abstain" and r["trace"]["reason"]=="paper_decision_persistence_failed"
    assert rt.book.snapshot.reserved_loss==0 and not rt.issued
    assert rt.engine.events[-1].state=="cancelled"
    resolve(rt,T)
    assert not rt.outcomes and not rt.paper_outcome_receipts


def test_failed_outcome_persistence_never_blocks_protection_or_learns(tmp_path,monkeypatch):
    store=TelemetryStore(tmp_path/"ledger")
    rt=with_store(store)
    cycle(rt,forecast=model("v1"))
    original=store.record_paper_outcome
    def fail(*_):raise sqlite3.OperationalError("disk unavailable")
    monkeypatch.setattr(store,"record_paper_outcome",fail)
    rt.on_quote(Quote(T+SEC,98.9,99))
    out=rt.on_quote(Quote(T+2*SEC,96,96.1))
    assert rt.engine.events[-1].state=="stop_exit" and rt.book.snapshot.reserved_loss==0
    receipt=out["paper_outcome_receipts"][0]
    assert out["paper_outcome_persistence_failures"]==[receipt["receipt_id"]]
    assert not rt.outcomes and len(rt.paper_outcome_receipts)==1
    assert store.paper_performance()["groups"][0]["closed_count"]==0
    # Explicit recovery only; never auto-learn/replay a previously closed trade.
    assert original(receipt)
    g=store.paper_performance()["groups"][0]
    assert g["closed_count"]==1 and g["net_pnl"]<0 and not rt.outcomes


def test_report_rejects_corrupted_stored_evidence(tmp_path):
    store=TelemetryStore(tmp_path/"ledger")
    trade(store)
    with sqlite3.connect(store.path) as db:
        db.execute("UPDATE paper_outcomes SET receipt_json='{}'")
    with pytest.raises(ValueError):
        store.paper_performance()
