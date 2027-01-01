"""Credential route locks protect operations, not delivery of completed responses."""
import http.client
import json
from concurrent.futures import ThreadPoolExecutor
from http.server import ThreadingHTTPServer
from threading import Event, Thread

import pytest

from ict_smc_quant import apify_calendar, mcp_gateway, secret_broker
from ict_smc_quant.broker_manager import BrokerManagerState, make_handler
from ict_smc_quant.telemetry import TelemetryStore


FIXTURE = "synthetic-provider-key-never-echo"
PROVIDER = secret_broker.FINANCIAL_DATASETS_PROVIDER
APIFY = secret_broker.APIFY_PROVIDER


@pytest.fixture
def server_fixture(tmp_path, monkeypatch):
    monkeypatch.delenv(secret_broker.FINANCIAL_DATASETS_ENV, raising=False)
    monkeypatch.delenv(secret_broker.APIFY_ENV, raising=False)
    monkeypatch.setenv("ICTSMC_TASK_HISTORY_DB", str(tmp_path / "tasks.sqlite3"))
    monkeypatch.setenv("ICT_SMC_DATA_DIR", str(tmp_path))
    entered, release = Event(), Event()
    calls = []
    control = {"block": None, "fail": None, "unexpected_authority": False}

    def operation(name):
        calls.append(name)
        if name == control["block"] and not entered.is_set():
            entered.set()
            if not release.wait(10):
                raise RuntimeError("fixture gate timed out")
        if name == control["fail"]:
            raise RuntimeError("untrusted detail: " + FIXTURE)

    class Vault:
        def __init__(self):
            self.values = {}

        def find_secret(self, ref):
            operation("status")
            return self.values.get(ref)

        def store_secret(self, ref, value):
            operation("save")
            self.values[ref] = value

        def delete_secret(self, ref):
            operation("forget")
            self.values.pop(ref, None)

    vault = Vault()
    state = BrokerManagerState(TelemetryStore(tmp_path / "telemetry.sqlite3"))
    state.provider_keys = secret_broker.provider_key_broker(vault)

    async def discover(broker, *, approved):
        assert approved is True and broker is state.provider_keys
        operation("discover")
        return {"tools": [{"name": FIXTURE}],
                "execution_authorized": control["unexpected_authority"]}

    def read_run(broker, run_id, *, approved):
        assert approved is True and broker is state.provider_keys
        assert run_id == "fixtureRun123"
        operation("import_calendar")
        return {"events": [{"inert": True}]}

    def store_snapshot(receipt, root):
        assert receipt == {"events": [{"inert": True}]} and root == str(tmp_path)
        operation("store_snapshot")

    monkeypatch.setattr(mcp_gateway, "discover_financial_datasets", discover)
    monkeypatch.setattr(apify_calendar, "read_completed_run", read_run)
    monkeypatch.setattr(apify_calendar, "store_snapshot", store_snapshot)

    handler = make_handler(state)
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    origin = f"http://127.0.0.1:{server.server_port}"

    def call(method, payload=None):
        conn = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=5)
        try:
            conn.request(method, "/api/provider-keys",
                         None if payload is None else json.dumps(payload),
                         {"Origin": origin, "Content-Type": "application/json"})
            response = conn.getresponse()
            raw = response.read()
            assert FIXTURE.encode() not in raw
            assert response.getheader("Cache-Control") == "no-store"
            return response.status, json.loads(raw)
        finally:
            conn.close()

    try:
        yield state, handler, call, control, calls, entered, release
    finally:
        release.set()
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
        state.tasks.close()


def payload(action, *, invalid=False):
    if action == "status":
        return "GET", None
    if action == "save":
        return "POST", {"action": action, "provider": PROVIDER,
                        "api_key": "" if invalid else FIXTURE}
    if action == "forget":
        return "POST", {"action": action, "provider": PROVIDER}
    if action == "discover":
        return "POST", {"action": action, "provider": PROVIDER, "approved": True}
    return "POST", {"action": "import_calendar", "provider": APIFY,
                    "approved": True, "run_id": "fixtureRun123"}


def seed(state, action):
    if action != "save":
        state.provider_keys.save_key(PROVIDER, FIXTURE)
    state.provider_keys.save_key(APIFY, FIXTURE)


def provider_state(result):
    return next(row for row in result["providers"] if row["provider"] == PROVIDER)["state"]


@pytest.mark.parametrize("action,failure,expected_code,expected_state", [
    ("status", None, 200, "stored"),
    ("save", None, 200, "stored"),
    ("forget", None, 200, "missing"),
    ("discover", None, 200, "stored"),
    ("import_calendar", None, 200, "stored"),
    ("save", "invalid", 400, "missing"),
    ("save", "save", 503, "missing"),
    ("forget", "forget", 503, "stored"),
    ("discover", "discover", 503, "stored"),
    ("discover", "authority", 503, "stored"),
    ("import_calendar", "import_calendar", 503, "stored"),
    ("import_calendar", "store_snapshot", 503, "stored"),
])
def test_completed_acknowledgement_releases_lock_before_response(
    server_fixture, monkeypatch, action, failure, expected_code, expected_state
):
    state, handler, call, control, calls, _, _ = server_fixture
    seed(state, action)
    calls.clear()
    control["fail"] = failure if failure not in ("invalid", "authority") else None
    control["unexpected_authority"] = failure == "authority"
    wrote, resume, finished = Event(), Event(), Event()
    first_lock = []
    original = handler._json

    def pause_after_write(self, code, data):
        # Pause ONLY the first response, immediately after the real
        # writer returns. No sleep or assertion races with the client.
        first = not wrote.is_set()
        if first:
            first_lock.append(state.provider_key_lock.locked())
        original(self, code, data)
        if first:
            wrote.set()
            try:
                resume.wait(10)
            finally:
                finished.set()

    monkeypatch.setattr(handler, "_json", pause_after_write)
    try:
        code, result = call(*payload(action, invalid=failure == "invalid"))
        assert code == expected_code
        assert wrote.wait(5)
        if code == 200:
            assert result["execution_authorized"] is False
            assert provider_state(result) == expected_state
            assert all(row["authentication_verified"] is False for row in result["providers"])
            if action == "discover":
                assert result["discovery"] == {"status": "discovery_ready", "tools_advertised": 1}
            if action == "import_calendar":
                assert result["calendar_import"] == {
                    "status": "supplemental_imported", "events": 1, "calendar_verified": False
                }
        else:
            assert set(result) == {"error"}
        # Even though the completed handler has not returned, a new
        # client request must see the current credential state, not 409.
        next_code, next_result = call("GET")
        assert next_code == 200, next_result
        assert provider_state(next_result) == expected_state
        assert first_lock == [False]
    finally:
        resume.set()
        if wrote.is_set():
            assert finished.wait(5)


@pytest.mark.parametrize("action", ["status", "save", "forget", "discover", "import_calendar"])
def test_genuinely_active_provider_operation_still_rejects_concurrent_requests(server_fixture, action):
    state, _, call, control, calls, entered, release = server_fixture
    seed(state, action)
    calls.clear()
    control["block"] = action
    with ThreadPoolExecutor(max_workers=1) as pool:
        pending = pool.submit(call, *payload(action))
        try:
            assert entered.wait(5) and state.provider_key_lock.locked()
            before = list(calls)
            assert call("GET") == (409, {"error": "Credential operation in progress"})
            for competing in ("save", "forget", "discover", "import_calendar"):
                assert call(*payload(competing)) == (409, {"error": "Credential operation in progress"})
            assert calls == before
        finally:
            release.set()
        code, result = pending.result(timeout=10)
    assert code == 200 and result["execution_authorized"] is False
    assert calls.count(action) >= 1
