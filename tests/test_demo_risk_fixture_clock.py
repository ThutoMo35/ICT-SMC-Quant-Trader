"""The positive browser fixture must not manufacture a new quote mid-request."""
import http.client
import json
import time
from http.server import ThreadingHTTPServer
from threading import Thread

from fixtures.demo_risk_browser_host import build_fixture


def test_fixture_refreshes_stale_tick_before_readonly_request(tmp_path, monkeypatch):
    monkeypatch.setenv("ICTSMC_TASK_HISTORY_DB", str(tmp_path / "tasks.sqlite3"))
    state, api, handler = build_fixture(tmp_path)
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    origin = f"http://127.0.0.1:{server.server_port}"
    payload = dict(symbol="EURUSD.a", side="buy", volume=.01, stop=1.199, target=1.203)

    def post(path, body):
        connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=8)
        try:
            connection.request("POST", path, json.dumps(body), {"Content-Type": "application/json", "Origin": origin})
            r = connection.getresponse()
            return r.status, json.loads(r.read())
        finally:
            connection.close()

    try:
        code, result = post("/api/mt5/reconcile", {})
        assert code == 200
        assert result["reconciliation"]["receipt_id"]
        # Reading the HTTP body can finish just before the server's
        # finally releases the management lock. This test models
        # sequential requests, not concurrent requests (which must 409).
        with state.mt5_lock:
            read = api.symbol_info_tick
        stamps = []

        def observe(symbol):
            tick = read(symbol)
            stamps.append(tick.time_msc)
            return tick

        api.symbol_info_tick = observe
        for _ in range(3):
            with state.mt5_lock:
                stale = int(time.time() * 1000) - 10000
                api.tick.time_msc = stale
                stamps.clear()
            code, result = post("/api/mt5/risk-preview", payload)
            assert code == 200, result
            valuation = result["valuation"]
            assert valuation["execution_authorized"] is False
            assert valuation["quote_time_ms"] > stale
            assert len(stamps) >= 2 and set(stamps) == {valuation["quote_time_ms"]}
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
        state.tasks.close()
