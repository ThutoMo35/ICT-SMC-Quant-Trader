"""Concurrent operator reads must not queue behind a long native broker call."""
import http.client
from http.server import ThreadingHTTPServer
import json
from threading import Event, Thread
import time
import pytest
from fixtures.demo_risk_browser_host import build_fixture
from ict_smc_quant.broker_manager import make_handler


@pytest.fixture
def broker(tmp_path, monkeypatch):
    monkeypatch.setenv("ICTSMC_TASK_HISTORY_DB", str(tmp_path / "tasks.sqlite3"))
    state, api, _ = build_fixture(tmp_path)
    # Deliberately use the production HTTP handler, not the positive fixture lock.
    server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(state))
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    origin = f"http://127.0.0.1:{server.server_port}"

    def request(path, payload=None, timeout=2):
        c = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=timeout)
        try:
            c.request("GET" if payload is None else "POST", path,
                      None if payload is None else json.dumps(payload),
                      {"Content-Type": "application/json", "Origin": origin})
            r = c.getresponse()
            return r.status, json.loads(r.read())
        finally:
            c.close()
    try:
        yield state, api, request
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
        state.tasks.close()


def test_busy_status_and_duplicate_rejection(broker):
    state, api, request = broker
    entered, release = Event(), Event()
    calls, results = [], []
    def controlled():
        with state.mt5_lock:
            calls.append(1)
            entered.set()
            assert release.wait(8)
            return {"receipt_id": "fixture", "fresh": False}
    state.reconcile_demo = controlled
    assert request("/api/status")[0] == 200
    t = Thread(target=lambda: results.append(request("/api/mt5/reconcile", {}, timeout=10)), daemon=True)
    t.start()
    assert entered.wait(3)
    try:
        code, status = request("/api/status", timeout=1)
        assert code == 200
        assert status["mt5_latency"]["state"] == "busy"
        assert status["mt5_latency"]["last_observed_state"] == "healthy"
        assert status["mt5"]["is_demo"] is True
        checks = status["demo_readiness"]["checks"]
        assert not checks["fresh_broker_heartbeat"]
        assert not status["demo_readiness"]["reconciliation"]["fresh"]
        assert not checks["fresh_read_only_account_risk_evidence"]
        assert not status["demo_readiness"]["demo_order_routing_enabled"]
        code, duplicate = request("/api/mt5/reconcile", {}, timeout=1)
        assert code == 409 and duplicate["code"] == "broker_busy"
        assert request("/api/mt5/disconnect", {}, timeout=1)[0] == 409
        assert calls == [1]
    finally:
        release.set()
        t.join(timeout=10)
    assert results[0][0] == 200
    code, status = request("/api/status")
    assert code == 200 and status["mt5_latency"]["state"] == "healthy"


def test_failed_poll_is_not_current_but_retains_last_snapshot(broker):
    state, api, request = broker
    assert request("/api/status")[1]["mt5_latency"]["state"] == "healthy"
    def fail():
        raise RuntimeError("fixture disconnected transport")
    api.terminal_info = fail
    code, response = request("/api/status")
    assert code == 200
    assert response["mt5_latency"]["state"] == "unavailable"
    assert response["mt5"]["is_demo"] is True
    assert not response["demo_readiness"]["checks"]["fresh_broker_heartbeat"]


def test_busy_during_native_status_refresh(broker, monkeypatch):
    state, api, request = broker
    assert request("/api/status")[0] == 200
    entered, release = Event(), Event()
    from ict_smc_quant import broker_manager
    original = broker_manager.account_detection
    def delayed(*args):
        entered.set()
        assert release.wait(8)
        return original(*args)
    monkeypatch.setattr(broker_manager, "account_detection", delayed)
    results = []
    thread = Thread(target=lambda: results.append(request("/api/status", timeout=10)), daemon=True)
    thread.start()
    assert entered.wait(3)
    try:
        code, status = request("/api/status", timeout=1)
        assert code == 200 and status["mt5_latency"]["state"] == "busy"
        assert not status["demo_readiness"]["reconciliation"]["fresh"]
        assert request("/api/mt5/reconcile", {}, timeout=1)[0] == 409
    finally:
        release.set()
        thread.join(timeout=10)
    assert results[0][0] == 200
    assert results[0][1]["mt5_latency"]["state"] == "healthy"


def test_busy_status_reads_committed_evidence_while_sqlite_writer_holds_lock(broker):
    """A busy native operation must not make the read-only UI wait on its SQL writer."""
    import sqlite3
    from datetime import datetime, timezone
    from ict_smc_quant.telemetry import stable_account_id

    state, api, request = broker
    account = stable_account_id("MT5", state.mt5_config.server_name, state.mt5_config.login)
    assert request("/api/status")[1]["mt5_latency"]["state"] == "healthy"
    assert state.reconcile_demo()["fresh"]
    stamp = datetime.now(timezone.utc).isoformat()
    db = sqlite3.connect(state.telemetry.path, isolation_level=None)
    try:
        assert db.execute("PRAGMA journal_mode").fetchone()[0].lower() == "wal"
        with state.mt5_lock:
            db.execute("BEGIN IMMEDIATE")
            db.execute("INSERT INTO demo_exposure_failures VALUES(?,?,?)",
                       (account, stamp, "session_changed"))
            try:
                code, status = request("/api/status", timeout=1)
                assert code == 200
                assert status["mt5_latency"]["state"] == "busy"
                assert status["demo_readiness"]["reconciliation"]["status"] == "observed"
                assert not status["demo_readiness"]["reconciliation"]["fresh"]
                assert not status["demo_readiness"]["checks"]["fresh_broker_heartbeat"]
                assert not status["demo_readiness"]["demo_order_routing_enabled"]
            finally:
                db.commit()
        code, status = request("/api/status")
        assert code == 200
        assert status["demo_readiness"]["reconciliation"]["status"] == "not_observed_this_session"
        assert not status["demo_readiness"]["reconciliation"]["fresh"]
    finally:
        db.close()
