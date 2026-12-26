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
    s = BrokerManagerState.__new__(BrokerManagerState)
    import threading
    s.lock = threading.RLock()
    s.mt4_snapshot = None
    s.mt4_last_gap_ms = None
    s.mt5_snapshot = None
    s.mt5_adapter = None
    s.mt5_config = None
    s.vault = FakeVault()
    s._tmp = tempfile.TemporaryDirectory()
    s.telemetry = TelemetryStore(Path(s._tmp.name) / 'telemetry.sqlite3')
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


@pytest.mark.parametrize("host", ["localhost:8000", "127.0.0.1", "[::1]:65535"])
def test_valid_loopback_host(host):
    from ict_smc_quant.broker_manager import valid_loopback_host
    assert valid_loopback_host(host)

@pytest.mark.parametrize("host", ["localhost:8000.evil", "localhost:0", "127.0.0.1:99999", "127.0.0.1:80@evil", "localhost.evil"])
def test_invalid_loopback_host(host):
    from ict_smc_quant.broker_manager import valid_loopback_host
    assert not valid_loopback_host(host)

def test_mt5_refresh_rejects_account_switch():
    from types import SimpleNamespace
    s=state()
    s.mt5_config=SimpleNamespace(login="123",server_name="Demo")
    s.mt5_snapshot={"login":"123"}
    class Adapter:
        _connected=True
        def _library(self):
            return SimpleNamespace(ACCOUNT_TRADE_MODE_DEMO=0,
                terminal_info=lambda:object(),
                account_info=lambda:SimpleNamespace(login=456,server="Demo",trade_mode=0))
        def disconnect(self): self._connected=False
    s.mt5_adapter=Adapter()
    s.refresh_mt5()
    assert s.mt5_snapshot is None
    assert not s.mt5_adapter._connected


def test_manager_authentication():
    import http.client
    from threading import Thread
    from http.server import ThreadingHTTPServer
    from ict_smc_quant.broker_manager import make_handler
    s = state()
    with ThreadingHTTPServer(("127.0.0.1", 0), make_handler(s, access_code="test")) as server:
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            def request(path, headers, method="GET"):
                connection = http.client.HTTPConnection(*server.server_address, timeout=3)
                try:
                    connection.request(method, path, "{}", headers)
                    return connection.getresponse().status
                finally:
                    connection.close()
            assert request("/api/status", {}) == 401
            assert request("/api/mt4/pair", {}, "POST") == 401
            headers = {"X-Manager-Code": "test"}
            assert request("/api/status", headers) == 200
            assert request("/api/mt4/pair", dict(headers, Origin="http://localhost:1"), "POST") == 403
            assert request("/api/mt4/pair", headers, "POST") == 200
        finally:
            server.shutdown()
            worker.join()


def test_poll_failure_invalidates_snapshot():
    from types import SimpleNamespace
    s = state()
    s.mt5_snapshot = {"login": "123"}
    s.mt5_adapter = SimpleNamespace(_connected=True, _library=lambda: None)
    s.refresh_mt5()
    assert s.mt5_snapshot is None
