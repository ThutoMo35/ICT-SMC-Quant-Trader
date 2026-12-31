"""Read-only HTTP scorecards use actual simulation receipts, no broker connection."""
from http.server import ThreadingHTTPServer
from threading import Thread
from urllib.request import urlopen
from urllib.error import HTTPError
from types import SimpleNamespace
import sqlite3,json

import pytest

from ict_smc_quant.broker_manager import make_handler
from ict_smc_quant.telemetry import TelemetryStore
from test_paper_ledger import with_store
from test_paper_receipt_attribution import model,resolve
from test_unified_runtime import T,cycle

PATH="/api/telemetry/paper-performance"


def seed(store):
    for mode in ("HISTORICAL_REPLAY","PROSPECTIVE_PAPER","HYBRID_FORWARD"):
        rt=with_store(store,mode,"matched-fixture")
        result=cycle(rt,forecast=model("v1"))
        assert result["status"]=="paper_pending"
        resolve(rt,T)
    rt=with_store(store,"PAPER_SIMULATION","unresolved-fixture")
    assert cycle(rt,forecast=model("v1"))["status"]=="paper_pending"


@pytest.fixture
def endpoint(tmp_path):
    store=TelemetryStore(tmp_path/"paper.db")
    server=ThreadingHTTPServer(("127.0.0.1",0),make_handler(SimpleNamespace(telemetry=store)))
    thread=Thread(target=server.serve_forever,daemon=True);thread.start()
    def get(path=PATH):
        try:r=urlopen(f"http://127.0.0.1:{server.server_port}"+path,timeout=4)
        except HTTPError as e:r=e
        with r:return r.status,json.loads(r.read())
    try:yield store,get
    finally:server.shutdown();server.server_close();thread.join(timeout=5)


def test_empty_and_invalid_query(endpoint):
    store,get=endpoint
    status,result=get()
    assert status==200 and result["groups"]==[] and result["decision_count"]==0
    assert result["execution_authorized"] is False
    assert get(PATH+"?account_id=bogus")[0]==400


def test_read_only_projection_matches_modes_without_pooling(endpoint):
    store,get=endpoint
    seed(store)
    status,result=get()
    assert status==200 and result["decision_count"]==4
    groups=result["groups"]
    assert len(groups)==4
    closed=[g for g in groups if g["closed_count"]]
    assert len(closed)==3 and len({g["comparison_id"] for g in closed})==1
    assert len({g["scope_id"] for g in closed})==3
    assert all(g["net_pnl"]==39 and g["profit_factor"] is None for g in closed)
    assert all(g["first_decision_utc"]==T.isoformat() and g["first_exit_utc"]>g["first_decision_utc"] for g in closed)
    other=[g for g in groups if not g["closed_count"]][0]
    assert other["unresolved_count"]==1 and other["net_pnl"] is None and other["first_exit_utc"] is None
    assert other["comparison_id"]!=closed[0]["comparison_id"]
    assert result["actual_broker_fill_verified"] is False and result["execution_authorized"] is False
    for g in groups:
        assert not {"receipt_json","proposal","model_members","setup_id","advisory_event_ids","receipt_id"} & g.keys()


def test_corruption_returns_error_not_empty_performance(endpoint):
    store,get=endpoint
    seed(store)
    with sqlite3.connect(store.path) as db:
        db.execute("UPDATE paper_outcomes SET receipt_json='{}'")
    status,result=get()
    assert status==503 and "groups" not in result


def test_report_limit_is_explicit(endpoint,monkeypatch):
    store,get=endpoint
    monkeypatch.setattr(store,"paper_performance",lambda:{"groups":[{}]*257})
    assert get()[0]==503


def test_different_model_or_policy_is_not_a_matching_cohort(endpoint):
    store,get=endpoint
    rt=with_store(store,"HISTORICAL_REPLAY","same")
    cycle(rt,forecast=model("v1"));resolve(rt,T)
    rt=with_store(store,"PROSPECTIVE_PAPER","same")
    cycle(rt,forecast=model("v2"));resolve(rt,T)
    rt=with_store(store,"HYBRID_FORWARD","same")
    cycle(rt,forecast=model("v1"),cost_bps=7);resolve(rt,T)
    status,result=get()
    assert status==200 and len(result["groups"])==3
    assert len({g["comparison_id"] for g in result["groups"]})==3


def test_entry_state_aggregates_only_and_rejects_corruption(endpoint):
    from ict_smc_quant.order_simulation import Quote
    from test_unified_runtime import SEC
    store, get = endpoint
    rt = with_store(store)
    cycle(rt)
    rt.on_quote(Quote(T + 60*SEC, 98.9, 99))
    status, report = get()
    assert status == 200
    g = report["groups"][0]
    assert g["entry_summary"]["expired_count"] == 1 and g["unresolved_count"] == 0
    assert g["entry_summary"]["nonfill_reasons"] == {"expiry": 1}
    assert not {"price", "bid", "ask", "receipt_id", "setup_id"} & g["entry_summary"].keys()
    with sqlite3.connect(store.path) as db:
        db.execute("UPDATE paper_entries SET receipt_id='corrupt'")
    assert get()[0] == 503


@pytest.mark.parametrize("age,reason", [(2, "spread_forecast_unqualified"), (60, "expiry")])
def test_spread_veto_reconciles_prior_limit_once(endpoint, age, reason):
    from ict_smc_quant.order_simulation import Quote
    from ict_smc_quant.unified_runtime import UnifiedRuntime
    from test_paper_ledger import reseal
    from test_unified_runtime import SEC, STEP, candles, runtime

    store, get = endpoint
    now = T + STEP
    issued = now - age * SEC
    rt = UnifiedRuntime(runtime(issued).book, "X", "SIM", quote_currency="USD",
                        account_currency="USD", max_spread=.2, round_trip_cost=1, telemetry=store)
    # The prior bar was processed late. The next closed bar triggers a new
    # setup, but its required spread forecast is unavailable.
    decision = cycle(rt, at=issued)["paper_decision_receipt"]
    assert rt.book.snapshot.reserved_loss > 0
    bars = candles() + [candles("sell", at=now)[-1]]
    result = cycle(rt, "sell", at=now, bars=bars, require_spread_forecast=True)
    assert result["trace"]["reason"] == "spread_forecast_unqualified"
    assert result["trace"]["withdrawn_ids"] == [decision["setup_id"]]
    assert rt.engine.events[-1].reasons == (reason,)
    assert rt.book.snapshot.reserved_loss == 0
    assert result["unmatched_paper_entry_events"] == 0
    entry, = result["paper_entry_receipts"]
    assert entry["decision_receipt_id"] == decision["receipt_id"]
    assert entry["reasons"] == [reason] and entry["price"] is None
    assert not result["paper_entry_persistence_failures"]
    assert not TelemetryStore(store.path).record_paper_entry(entry)
    if reason != "expiry":
        with pytest.raises(ValueError, match="invalid strategy withdrawal"):
            store.record_paper_entry(reseal(entry, reasons=["invented_unqualified"]))
        with pytest.raises(ValueError, match="invalid fill rejection"):
            store.record_paper_entry(reseal(entry, bid=98.9, ask=99))
    assert not rt.on_quote(Quote(now + SEC, 98.9, 99))["paper_entry_receipts"]
    assert not rt.issued and not rt.outcomes

    status, report = get()
    assert status == 200 and report["decision_count"] == 1
    group, = report["groups"]
    summary = group["entry_summary"]
    assert summary["nonfill_reasons"] == {reason: 1}
    assert summary["expired_count" if age == 60 else "cancelled_count"] == 1
    assert summary["unknown_count"] == group["unresolved_count"] == group["closed_count"] == 0
    assert group["net_pnl"] is group["win_rate"] is None
