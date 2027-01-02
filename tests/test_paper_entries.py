"""Entry reconciliation across actual runtime, SQLite, and scorecard boundaries."""
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
import sqlite3

import pytest

from ict_smc_quant import paper_attribution as paper
from ict_smc_quant.order_simulation import Quote
from ict_smc_quant.telemetry import TelemetryStore
from test_paper_ledger import with_store, reseal
from test_unified_runtime import T, SEC, cycle, forbidden, runtime


@pytest.fixture
def ledger(tmp_path):
    return TelemetryStore(tmp_path / "entries.sqlite")


def score(store):
    return TelemetryStore(store.path).paper_performance()["groups"][0]


@pytest.mark.parametrize("side,bid,ask,exit_bid,exit_ask", [
    ("buy", 98.8, 98.9, 104, 104.1), ("sell", 101.1, 101.2, 95.9, 96),
])
def test_observed_limit_fill_then_exit_survives_restart(ledger, side, bid, ask, exit_bid, exit_ask):
    rt = with_store(ledger)
    d = cycle(rt, side)["paper_decision_receipt"]
    assert score(ledger)["entry_summary"]["unknown_count"] == 1
    result = rt.on_quote(Quote(T + 2*SEC, bid, ask))
    entry = result["paper_entry_receipts"][0]
    assert entry["decision_receipt_id"] == d["receipt_id"]
    assert entry["state"] == "hypothetical_fill" and not entry["execution_authorized"]
    assert not ledger.record_paper_entry(entry)
    g = score(ledger)
    s = g["entry_summary"]
    assert g["unresolved_count"] == s["unsettled_fill_count"] == s["filled_count"] == 1
    assert s["unknown_count"] == 0 and s["fill_rate"] == 1
    assert g["net_pnl"] is None and not rt.outcomes
    assert s["median_fill_delay_seconds"] == 2
    assert s["mean_entry_improvement_bps"] == pytest.approx(1000 / d["proposal"]["entry"])
    assert s["mean_fill_spread_bps"] == pytest.approx(1000 / entry["price"])
    entry["price"] = -9
    assert rt.paper_entry_receipts[0]["price"] > 0
    out = rt.on_quote(Quote(T + 3*SEC, exit_bid, exit_ask))["paper_outcome_receipts"][0]
    g = score(ledger)
    s = g["entry_summary"]
    assert g["closed_count"] == s["filled_count"] == 1
    assert s["unsettled_fill_count"] == g["unresolved_count"] == 0
    assert s["mean_realized_r"] == pytest.approx(out["net_pnl"]/out["entry_risk_cash"])
    assert s["max_favorable_excursion_r"] == out["favorable_excursion_r"]
    assert s["max_adverse_excursion_r"] == out["adverse_excursion_r"]
    assert len(rt.outcomes) == 1


@pytest.mark.parametrize("trigger,reason", [
    ("quote_expiry", "expiry"), ("cycle_expiry", "expiry"),
    ("quote_invalidated", "invalidated"), ("halt", "unhealthy_or_killed"),
    ("withdraw", "top_down_not_aligned"), ("crosscheck", "crosscheck_unqualified"),
])
def test_nonfills_preserve_reasons_with_no_training_or_profit(ledger, trigger, reason):
    rt = with_store(ledger)
    cycle(rt)
    if trigger == "cycle_expiry":
        result = cycle(rt, at=T+60*SEC, forecast=forbidden)
    elif trigger in ("withdraw", "crosscheck"):
        result = cycle(rt, at=T+SEC, forecast=forbidden, require_top_down=trigger=="withdraw",
                       require_crosscheck=trigger=="crosscheck")
    else:
        if trigger == "halt":
            rt.book.halt()
        result = rt.on_quote(Quote(T+(60 if trigger=="quote_expiry" else 1)*SEC,
                                   96 if trigger=="quote_invalidated" else 98.9, 99))
    entry, = result["paper_entry_receipts"]
    assert entry["reasons"] == [reason] and entry["price"] is None
    assert not result["paper_entry_persistence_failures"]
    assert not rt.issued and not rt.outcomes and not rt.paper_outcome_receipts
    assert rt.book.snapshot.reserved_loss == 0
    assert not ledger.record_paper_entry(entry)
    g = score(ledger)
    s = g["entry_summary"]
    assert s["expired_count" if reason == "expiry" else "cancelled_count"] == 1
    assert s["nonfill_reasons"] == {reason: 1}
    assert s["fill_rate"] == 0 and s["median_fill_delay_seconds"] is None
    assert g["closed_count"] == g["unresolved_count"] == 0
    assert g["wins"] == g["losses"] == g["breakeven"] == 0
    assert g["net_pnl"] is g["win_rate"] is s["mean_realized_r"] is None


def test_quote_waiting_for_spread_or_limit_is_not_a_terminal_event(ledger):
    rt = with_store(ledger)
    cycle(rt)
    for q in [Quote(T, 98.9, 99), Quote(T+SEC, 98, 99), Quote(T+2*SEC, 99, 99.1)]:
        assert not rt.on_quote(q)["paper_entry_receipts"]
    s = score(ledger)["entry_summary"]
    assert s["unknown_count"] == 1 and s["fill_rate"] is None
    assert not s["nonfill_reasons"] and rt.issued


def test_restart_does_not_repeat_same_setup_at_new_timestamp(ledger):
    first = with_store(ledger)
    cycle(first)
    first.on_quote(Quote(T+60*SEC, 98.9, 99))
    again = with_store(TelemetryStore(ledger.path))
    r = cycle(again, at=T+61*SEC)
    assert r["trace"]["reason"] == "duplicate_paper_decision"
    assert not again.issued and again.book.snapshot.reserved_loss == 0
    assert score(ledger)["decision_count"] == 1
    assert cycle(with_store(ledger, cohort="other"), at=T+61*SEC)["status"] == "paper_pending"
    assert cycle(with_store(ledger, mode="HYBRID_FORWARD"), at=T+61*SEC)["status"] == "paper_pending"


def test_setup_claim_is_atomic_across_writers(ledger):
    decisions = [cycle(runtime(), at=T+i*SEC)["paper_decision_receipt"] for i in range(6)]
    with ThreadPoolExecutor(max_workers=6) as pool:
        assert sum(pool.map(ledger.record_paper_decision, decisions)) == 1
    assert score(ledger)["decision_count"] == 1


def test_reject_tampered_state_and_conflicting_outcomes(ledger, tmp_path):
    rt = with_store(ledger)
    d = cycle(rt)["paper_decision_receipt"]
    e = rt.on_quote(Quote(T+SEC, 98.9, 99))["paper_entry_receipts"][0]
    out = rt.on_quote(Quote(T+4*SEC, 104, 104.1))["paper_outcome_receipts"][0]
    fresh = TelemetryStore(tmp_path/"fresh.db")
    with pytest.raises(ValueError):
        fresh.record_paper_entry(e)
    fresh.record_paper_decision(d)
    for edit in ({"price": 98.9}, {"at": d["issued_at"]}, {"at": (T+60*SEC).isoformat()},
                 {"bid": 98}, {"bid": True}, {"ask": 99.5, "price": 99.5},
                 {"entry_risk_cash": 1}, {"execution_authorized": True},
                 {"actual_broker_fill_verified": True}, {"state": "expired"},
                 {"reasons": ["arbitrary_free_text"]}, {"net_pnl": 50}):
        with pytest.raises(ValueError):
            fresh.record_paper_entry(reseal(e, **edit))
    with pytest.raises(ValueError):
        fresh.record_paper_outcome(out)
    fresh.record_paper_entry(e)
    with pytest.raises(ValueError):
        fresh.record_paper_entry(reseal(e, at=(T+2*SEC).isoformat()))
    for edit in ({"simulated_fill_at": (T+2*SEC).isoformat()}, {"entry_risk_cash": 20}):
        with pytest.raises(ValueError):
            fresh.record_paper_outcome(reseal(out, **edit))
    with sqlite3.connect(ledger.path) as db:
        db.execute("UPDATE paper_entries SET receipt_json='{}'")
    with pytest.raises(ValueError):
        ledger.paper_performance()


def test_expired_order_cannot_also_have_a_settlement(ledger):
    first = with_store(ledger)
    d = cycle(first)["paper_decision_receipt"]
    first.on_quote(Quote(T+60*SEC, 98.9, 99))
    other = with_store(None)
    assert cycle(other)["paper_decision_receipt"] == d
    other.on_quote(Quote(T+SEC, 98.9, 99))
    out = other.on_quote(Quote(T+2*SEC, 104, 104.1))["paper_outcome_receipts"][0]
    with pytest.raises(ValueError):
        ledger.record_paper_outcome(out)
    assert score(ledger)["net_pnl"] is None


def test_failed_fill_write_never_blocks_protection_or_teaches_a_label(ledger, monkeypatch):
    rt = with_store(ledger)
    cycle(rt)
    def unavailable(*args):
        raise sqlite3.OperationalError("unavailable")
    with monkeypatch.context() as patch:
        patch.setattr(ledger, "record_paper_entry", unavailable)
        result = rt.on_quote(Quote(T+SEC, 98.9, 99))
    entry, = rt.paper_entry_receipts
    assert result["paper_entry_persistence_failures"] == [entry["receipt_id"]]
    close = rt.on_quote(Quote(T+2*SEC, 95, 95.1))
    assert close["paper_outcome_persistence_failures"]
    assert rt.engine.events[-1].state == "stop_exit" and rt.book.snapshot.reserved_loss == 0
    assert not rt.outcomes and score(ledger)["net_pnl"] is None
    assert ledger.record_paper_entry(entry)
    assert ledger.record_paper_outcome(rt.paper_outcome_receipts[0])
    assert score(ledger)["losses"] == 1 and not rt.outcomes


def test_failed_cycle_write_closes_only_its_new_pending_decision(ledger, monkeypatch):
    def unavailable(*args):
        raise sqlite3.OperationalError("unavailable")
    monkeypatch.setattr(ledger, "record_paper_cycle", unavailable)
    rt = with_store(ledger)
    r = cycle(rt)
    assert r["status"] == "abstain" and not rt.issued
    assert score(ledger)["entry_summary"]["nonfill_reasons"] == {"paper_cycle_persistence_failed": 1}
    assert ledger.paper_decision_coverage()["accepted_decisions_without_cycle_receipt"] == 1


def test_legacy_decision_and_closed_outcome_remain_readable(ledger):
    rt = runtime()
    d = cycle(rt)["paper_decision_receipt"]
    rt.on_quote(Quote(T+SEC, 98.9, 99))
    out = rt.on_quote(Quote(T+2*SEC, 104, 104.1))["paper_outcome_receipts"][0]
    policy = dict(d["policy"])
    policy.pop("limit_lifetime_seconds")
    old = reseal(d, policy=policy, configuration_id=paper.digest(policy))
    old_out = reseal(out, configuration_id=old["configuration_id"], decision_receipt_id=old["receipt_id"])
    assert ledger.record_paper_decision(old)
    assert score(ledger)["entry_summary"]["unknown_count"] == 1
    assert ledger.record_paper_outcome(old_out)
    g = score(ledger)
    assert g["entry_summary"]["filled_count"] == g["closed_count"] == 1
    assert g["entry_summary"]["mean_fill_spread_bps"] is None
    assert g["net_pnl"] == 39


@pytest.mark.parametrize("ttl", [True, 0, 60.0, 120])
def test_invalid_lifetime_cannot_enter_the_ledger(ledger, ttl):
    d = cycle(runtime())["paper_decision_receipt"]
    policy = dict(d["policy"], limit_lifetime_seconds=ttl)
    with pytest.raises(ValueError):
        ledger.record_paper_decision(reseal(d, policy=policy, configuration_id=paper.digest(policy)))


def test_nonfills_do_not_dilute_win_rate_in_a_mixed_group(ledger):
    from test_unified_runtime import STEP, candles
    from test_paper_receipt_attribution import advance, resolve
    rt = with_store(ledger)
    cycle(rt)
    rt.on_quote(Quote(T+60*SEC, 98.9, 99))
    advance(rt)
    cycle(rt, at=T+STEP, bars=candles(at=T+STEP))
    assert score(ledger)["entry_summary"]["fill_rate"] is None
    resolve(rt, T+STEP)
    report = ledger.paper_performance()
    g, = report["groups"]
    assert g["decision_count"] == 2 and g["closed_count"] == 1 and not g["unresolved_count"]
    assert g["entry_summary"]["fill_rate"] == .5 and g["entry_summary"]["expired_count"] == 1
    assert g["win_rate"] == 1 and g["expectancy"] == g["net_pnl"] == 39


def test_unverifiable_entry_does_not_train_even_without_sqlite(monkeypatch):
    from ict_smc_quant import paper_entries
    rt = runtime()
    cycle(rt)
    def invalid(*args):
        raise ValueError("invalid entry")
    monkeypatch.setattr(paper_entries, "make", invalid)
    assert rt.on_quote(Quote(T+SEC, 98.9, 99))["unmatched_paper_entry_events"] == 1
    rt.on_quote(Quote(T+2*SEC, 96, 96.1))
    assert rt.book.snapshot.reserved_loss == 0 and not rt.outcomes
