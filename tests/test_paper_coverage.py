"""Coverage is a denominator of completed evaluations, never fabricated P&L."""
import sqlite3
from copy import deepcopy

import pytest

from ict_smc_quant import paper_coverage as coverage
from ict_smc_quant.telemetry import TelemetryStore
from ict_smc_quant.unified_runtime import UnifiedRuntime
from test_paper_ledger import with_store,reseal
from test_paper_receipt_attribution import model,resolve
from test_unified_runtime import T,STEP,SEC,cycle,candles,runtime,forbidden


def test_skipped_scan_empty_scan_and_empty_forecast_remain_distinct(tmp_path):
    store=TelemetryStore(tmp_path/"paper.db")
    stale=cycle(with_store(store),at=T+STEP,forecast=forbidden)
    assert stale["trace"]["reason"]=="stale_bars"
    receipt=stale["paper_cycle_receipt"]
    assert receipt["candidate_count"] is None and receipt["forecast_member_count"] is None
    assert receipt["scan_ran"] is receipt["forecast_called"] is False
    # Separate exact timestamps within a declared scope; none is a trade.
    empty=cycle(with_store(store),bars=candles(None),forecast=forbidden)
    assert empty["trace"]["reason"]=="no_setup" and empty["paper_cycle_receipt"]["candidate_count"]==0
    noforecast=cycle(with_store(store),bars=candles(at=T+2*STEP),at=T+2*STEP,forecast=lambda *_:[])
    assert noforecast["trace"]["reason"]=="no_forecast"
    assert noforecast["paper_cycle_receipt"]["forecast_member_count"]==0
    report=TelemetryStore(store.path).paper_decision_coverage()
    assert report["attempt_count"]==3 and report["missed_opportunity_profit"] is None
    assert min(g["first_decision_utc"] for g in report["groups"])==T.isoformat()
    assert max(g["last_decision_utc"] for g in report["groups"])==(T+2*STEP).isoformat()
    assert all(g["first_decision_utc"]<=g["last_decision_utc"] for g in report["groups"])
    assert sum(g["scans_skipped"] for g in report["groups"])==1
    assert sum(g["observed_empty_scans"] for g in report["groups"])==1
    assert sum(g["empty_forecasts"] for g in report["groups"])==1
    assert all(g["accepted_intents"]==0 for g in report["groups"])
    assert store.paper_performance()["decision_count"]==0


def test_accepted_attempt_bound_to_persisted_decision_and_separate_settlement(tmp_path):
    store=TelemetryStore(tmp_path/"paper.db")
    rt=with_store(store)
    result=cycle(rt,forecast=model("v1"))
    r=result["paper_cycle_receipt"];d=result["paper_decision_receipt"]
    assert result["paper_cycle_persistence"]=="recorded"
    assert r["status"]=="paper_pending" and r["decision_receipt_id"]==d["receipt_id"]
    assert r["validated_model_version"]==d["model_version"]
    report=store.paper_decision_coverage()
    assert report["groups"][0]["accepted_intents"]==1
    assert report["accepted_decisions_without_cycle_receipt"]==0
    assert store.paper_performance()["groups"][0]["closed_count"]==0
    resolve(rt,T)
    assert store.paper_performance()["groups"][0]["net_pnl"]==39
    assert store.paper_decision_coverage()==report


def test_risk_rejected_attempt_not_counted_as_trade(tmp_path):
    store=TelemetryStore(tmp_path/"paper.db")
    base=runtime(killed=True)
    rt=UnifiedRuntime(base.book,"X","SIM",quote_currency="USD",account_currency="USD",
        max_spread=.2,round_trip_cost=1,telemetry=store)
    result=cycle(rt,forecast=model("v1"))
    assert result["status"]=="risk_rejected" and result["paper_cycle_receipt"]["decision_receipt_id"] is None
    g=store.paper_decision_coverage()["groups"][0]
    assert g["risk_rejections"]==1 and g["validated_forecasts"]==1 and g["accepted_intents"]==0
    assert not store.paper_performance()["groups"]


def test_duplicate_and_conflicting_replay_does_not_inflate_coverage(tmp_path):
    store=TelemetryStore(tmp_path/"paper.db")
    first=cycle(with_store(store),forecast=lambda *_:[])
    again=cycle(with_store(TelemetryStore(store.path)),forecast=lambda *_:[])
    assert first["paper_cycle_receipt"]==again["paper_cycle_receipt"]
    assert again["paper_cycle_persistence"]=="already_recorded"
    conflict=cycle(with_store(store),bars=candles(None),forecast=forbidden)
    assert conflict["paper_cycle_persistence"]=="unavailable" and conflict["trace"]["reason"]=="no_setup"
    assert store.paper_decision_coverage()["attempt_count"]==1


def test_cycle_storage_failure_withdraws_only_new_intent(tmp_path,monkeypatch):
    store=TelemetryStore(tmp_path/"paper.db")
    rt=with_store(store)
    def fail(*_):raise sqlite3.OperationalError("disk unavailable")
    monkeypatch.setattr(store,"record_paper_cycle",fail)
    r=cycle(rt,forecast=model("v1"))
    assert r["status"]=="abstain" and r["trace"]["reason"]=="paper_cycle_persistence_failed"
    assert r["paper_cycle_persistence"]=="unavailable"
    assert rt.book.snapshot.reserved_loss==0 and not rt.issued
    resolve(rt,T)
    assert not rt.outcomes and store.paper_performance()["groups"][0]["closed_count"]==0
    assert store.paper_decision_coverage()["accepted_decisions_without_cycle_receipt"]==1


def test_conflicting_link_or_false_scanner_count_is_rejected(tmp_path):
    store=TelemetryStore(tmp_path/"paper.db")
    r=cycle(with_store(store),forecast=model("v1"))
    c=r["paper_cycle_receipt"]
    empty=TelemetryStore(tmp_path/"empty.db")
    with pytest.raises(ValueError,match="missing linked"):
        empty.record_paper_cycle(c)
    empty.record_paper_decision(r["paper_decision_receipt"])
    wrong=deepcopy(c["policy"]);wrong["cost_bps"]=17
    from ict_smc_quant.paper_attribution import digest
    with pytest.raises(ValueError,match="policy mismatch"):
        empty.record_paper_cycle(reseal(c,policy=wrong,coverage_policy_id=digest(wrong)))
    with pytest.raises(ValueError):
        empty.record_paper_cycle(reseal(c,scan_ran=False))
    assert not empty.paper_decision_coverage()["groups"]


def test_coverage_reports_refuse_corruption_or_truncation(tmp_path):
    store=TelemetryStore(tmp_path/"paper.db")
    cycle(with_store(store),forecast=lambda *_:[])
    cycle(with_store(store,"HISTORICAL_REPLAY","test"),forecast=lambda *_:[])
    with pytest.raises(ValueError,match="bound"):
        store.paper_decision_coverage(max_attempts=1)
    with sqlite3.connect(store.path) as db:
        db.execute("UPDATE paper_cycles SET receipt_json='{}'")
    with pytest.raises(ValueError):
        store.paper_decision_coverage()


def test_failed_forecast_keeps_unknown_member_count(tmp_path):
    store=TelemetryStore(tmp_path/"paper.db")
    def fail(*_):raise RuntimeError("private adapter failure")
    r=cycle(with_store(store),forecast=fail)
    c=r["paper_cycle_receipt"]
    assert c["forecast_called"] and c["forecast_member_count"] is None
    assert c["validated_model_version"] is None and c["reason"]=="forecast_error"
    assert "private adapter failure" not in str(c)


def test_read_only_http_coverage_and_corrupt_evidence(tmp_path):
    from http.server import ThreadingHTTPServer
    from threading import Thread
    from urllib.request import urlopen
    from urllib.error import HTTPError
    from types import SimpleNamespace
    from ict_smc_quant.broker_manager import make_handler
    import json
    store=TelemetryStore(tmp_path/"paper.db")
    cycle(with_store(store),forecast=lambda *_:[])
    server=ThreadingHTTPServer(("127.0.0.1",0),make_handler(SimpleNamespace(telemetry=store)))
    worker=Thread(target=server.serve_forever,daemon=True);worker.start()
    url=f"http://127.0.0.1:{server.server_port}/api/telemetry/paper-coverage"
    try:
        with urlopen(url,timeout=3) as response:
            assert response.headers["Cache-Control"]=="no-store"
            report=json.load(response)
        assert report["attempt_count"]==1 and report["execution_authorized"] is False
        assert report["groups"][0]["empty_forecasts"]==1
        assert "receipt_json" not in str(report) and "policy" not in report["groups"][0]
        with pytest.raises(HTTPError) as invalid:
            urlopen(url+"?unexpected=1",timeout=3)
        assert invalid.value.code==400
        with sqlite3.connect(store.path) as db:
            db.execute("UPDATE paper_cycles SET receipt_json='{}'")
        with pytest.raises(HTTPError) as corrupt:
            urlopen(url,timeout=3)
        assert corrupt.value.code==503
    finally:
        server.shutdown();server.server_close();worker.join(timeout=3)
