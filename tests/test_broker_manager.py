import time
import tempfile
from pathlib import Path
from ict_smc_quant.telemetry import TelemetryStore
import pytest
from ict_smc_quant.broker_manager import BrokerManagerState, latency_status


class FakeVault:
    def __init__(self): self.data = {}
    def store_secret(self, k, v): self.data[k] = v
    def get_secret(self, k):
        if k not in self.data: raise RuntimeError("missing")
        return self.data[k]


def state():
    tmp = tempfile.TemporaryDirectory()
    s = BrokerManagerState(TelemetryStore(Path(tmp.name) / 'telemetry.sqlite3'))
    s._tmp = tmp
    s.vault = FakeVault()
    return s


def payload(**kw):
    d = dict(broker_company="Demo Broker Ltd", server="Demo-Server", login="12345",
             currency="USD", balance=1000, equity=1000, free_margin=1000,
             leverage=100, is_demo=True, terminal_ping_ms=45,
             bridge_rtt_ms=8, heartbeat_interval_ms=5000)
    d.update(kw)
    return d


def test_mt4_pair_and_demo_heartbeat():
    s = state()
    token = "very-secret-token"
    s.vault.store_secret("mt4-readonly-bridge-pairing-token", token)
    s.accept_mt4(token, payload(), time.time())
    assert s.status()["mt4"]["server"] == "Demo-Server"
    assert s.status()["execution_mode"] == "READ_ONLY_DEMO_VALIDATION"
    assert s.telemetry.summary()["account_snapshots"] == 1


def test_mt4_rejects_wrong_pairing_token():
    s = state()
    s.vault.store_secret("mt4-readonly-bridge-pairing-token", "correct")
    with pytest.raises(PermissionError):
        s.accept_mt4("wrong", payload(), time.time())


def test_mt4_rejects_live_account():
    s = state()
    s.vault.store_secret("mt4-readonly-bridge-pairing-token", "correct")
    with pytest.raises(PermissionError):
        s.accept_mt4("correct", payload(is_demo=False), time.time())


def test_latency_states_and_metrics():
    assert latency_status(None)["state"] == "not_connected"
    snap = {"received_epoch": 100.0, "heartbeat_interval_ms": 5000,
            "bridge_rtt_ms": 12, "terminal_ping_ms": 34, "jitter_ms": 3}
    assert latency_status(snap, 101.0)["state"] == "healthy"
    assert latency_status(snap, 121.0)["state"] == "stale"


def test_mt4_rejects_non_finite_telemetry():
    s = state()
    s.vault.store_secret("mt4-readonly-bridge-pairing-token", "correct")
    with pytest.raises(ValueError):
        s.accept_mt4("correct", payload(balance=float("nan")), time.time())


def test_latency_flags_high_ping():
    snap = {"received_epoch": 100.0, "heartbeat_interval_ms": 5000,
            "bridge_rtt_ms": 10, "terminal_ping_ms": 650, "jitter_ms": 5}
    assert latency_status(snap, 100.5)["state"] == "high_latency"


def test_management_requires_exact_origin_but_allows_paired_heartbeat():
    import http.client
    from threading import Thread
    from http.server import ThreadingHTTPServer
    from ict_smc_quant.broker_manager import make_handler
    s = state()
    s.vault.store_secret('mt4-readonly-bridge-pairing-token', 'correct')
    server = ThreadingHTTPServer(('127.0.0.1', 0), make_handler(s))
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    def post(path, headers=None, data=None):
        import json
        conn = http.client.HTTPConnection('127.0.0.1', server.server_port, timeout=3)
        try:
            conn.request('POST', path, json.dumps(data or {}), dict({'Content-Type':'application/json'}, **(headers or {})))
            result = conn.getresponse()
            result.read()
            return result.status
        finally:
            conn.close()
    try:
        origin = f'http://127.0.0.1:{server.server_port}'
        assert post('/api/mt4/pair') == 403
        assert post('/api/mt4/pair', {'Origin': origin + '.invalid'}) == 403
        assert post('/api/mt4/heartbeat', {'Authorization':'Bearer correct'}, payload()) == 200
        assert post('/api/mt4/pair', {'Origin': origin}) == 200
    finally:
        server.shutdown()
        thread.join()
        server.server_close()
        s.tasks.close()


def test_contract_endpoint_requires_local_origin_and_connected_demo():
    import http.client,json
    from threading import Thread
    from http.server import ThreadingHTTPServer
    from ict_smc_quant.broker_manager import make_handler
    s=state();server=ThreadingHTTPServer(("127.0.0.1",0),make_handler(s));thread=Thread(target=server.serve_forever,daemon=True);thread.start()
    def post(origin=None):
        conn=http.client.HTTPConnection("127.0.0.1",server.server_port,timeout=3)
        headers={"Content-Type":"application/json"}
        if origin:headers["Origin"]=origin
        try:
            conn.request("POST","/api/mt5/contract",json.dumps({"symbol":"EURUSD"}),headers)
            r=conn.getresponse();return r.status,json.loads(r.read())
        finally:conn.close()
    try:
        origin=f"http://127.0.0.1:{server.server_port}"
        assert post()[0]==403
        assert post(origin)[0]==400
    finally:server.shutdown();thread.join();server.server_close();s.tasks.close()
