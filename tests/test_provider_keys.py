import pytest
from ict_smc_quant import secret_broker as sb


class Vault:
    def __init__(self):
        self.values = {}
    def find_secret(self, ref):
        return self.values.get(ref)
    def store_secret(self, ref, value):
        self.values[ref] = value
    def delete_secret(self, ref):
        self.values.pop(ref, None)


def test_missing_store_resolve_forget(monkeypatch):
    monkeypatch.delenv("ICT_SECRET_FINANCIAL_DATASETS_API_KEY", raising=False)
    vault = Vault()
    broker = sb.provider_key_broker(vault)
    provider = "financial-datasets"
    assert broker.key_status()[0]["state"] == "missing"
    broker.save_key(provider, "fixture-not-a-real-key")
    assert broker.key_status()[0]["state"] == "stored"
    assert "fixture-not-a-real-key" not in repr(broker.key_status())
    assert broker.resolve(trusted_adapter="financial-datasets-mcp", provider=provider, scope="market_data") == "fixture-not-a-real-key"
    with pytest.raises(PermissionError):
        broker.resolve(trusted_adapter="model", provider=provider, scope="market_data")
    with pytest.raises(PermissionError):
        broker.resolve(trusted_adapter="financial-datasets-mcp", provider=provider, scope="trade")
    broker.forget_key(provider)
    assert broker.key_status()[0]["state"] == "missing"


@pytest.mark.parametrize("value", ["", " ", "x\n", "x y", "x"*4097, None, 123])
def test_validate_key_without_echo(monkeypatch, value):
    monkeypatch.delenv("ICT_SECRET_FINANCIAL_DATASETS_API_KEY", raising=False)
    vault = Vault()
    broker = sb.provider_key_broker(vault)
    with pytest.raises(ValueError):
        broker.save_key("financial-datasets", value)
    assert vault.values == {}


def test_unknown_provider_rejected(monkeypatch):
    broker = sb.provider_key_broker(Vault())
    with pytest.raises(ValueError):
        broker.save_key("arbitrary", "fixture")


def test_environment_precedence_and_invalid_override(monkeypatch):
    vault = Vault()
    broker = sb.provider_key_broker(vault)
    broker.save_key("financial-datasets", "stored-fixture")
    monkeypatch.setenv(sb.FINANCIAL_DATASETS_ENV, "environment-fixture")
    assert broker.key_status()[0]["state"] == "environment"
    assert broker.key_status()[0]["storage"] == "stored"
    assert broker.resolve(trusted_adapter=sb.FINANCIAL_DATASETS_ADAPTER,
                          provider=sb.FINANCIAL_DATASETS_PROVIDER, scope="market_data") == "environment-fixture"
    monkeypatch.setenv(sb.FINANCIAL_DATASETS_ENV, " ")
    assert broker.key_status()[0]["state"] == "invalid"
    with pytest.raises(PermissionError):
        broker.resolve(trusted_adapter=sb.FINANCIAL_DATASETS_ADAPTER,
                       provider=sb.FINANCIAL_DATASETS_PROVIDER, scope="market_data")


def test_unavailable_keychain_no_fallback_or_exception_echo(monkeypatch):
    monkeypatch.delenv(sb.FINANCIAL_DATASETS_ENV, raising=False)
    class Unavailable:
        def find_secret(self, *args): raise RuntimeError("private backend detail")
        def store_secret(self, *args): raise RuntimeError("private backend detail")
    broker = sb.provider_key_broker(Unavailable())
    assert broker.key_status()[0]["state"] == "unavailable"
    with pytest.raises(RuntimeError, match="Native OS keychain could not save") as err:
        broker.save_key("financial-datasets", "fixture")
    assert "private backend detail" not in str(err.value)


def test_native_keychain_disallows_positive_priority_untrusted_backend():
    from ict_smc_quant.broker_connection import OSKeyringSecretProvider
    class Plaintext:
        priority = 2
    class FakeKeyring:
        @staticmethod
        def get_keyring(): return Plaintext()
        @staticmethod
        def set_password(*args): pytest.fail("untrusted keychain reached")
    with pytest.raises(RuntimeError, match="recognized native"):
        OSKeyringSecretProvider(FakeKeyring, require_native=True).store_secret("ref", "fixture")


def test_actual_http_status_save_forget_and_reject_untrusted(tmp_path, monkeypatch):
    import http.client
    import json
    from http.server import ThreadingHTTPServer
    from threading import Thread
    from ict_smc_quant.broker_manager import BrokerManagerState, make_handler
    from ict_smc_quant.telemetry import TelemetryStore
    monkeypatch.delenv(sb.FINANCIAL_DATASETS_ENV, raising=False)
    vault = Vault()
    state = BrokerManagerState(TelemetryStore(tmp_path / "telemetry.sqlite3"))
    state.provider_keys = sb.provider_key_broker(vault)
    server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(state))
    thread = Thread(target=server.serve_forever, daemon=True); thread.start()
    origin = f"http://127.0.0.1:{server.server_port}"
    credential = "fixture-do-not-echo"
    def request(method, path="/api/provider-keys", payload=None, headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=3)
        try:
            conn.request(method,path,None if payload is None else json.dumps(payload),headers or {})
            r = conn.getresponse(); raw = r.read().decode()
            assert credential not in raw
            assert r.getheader("Cache-Control") == "no-store"
            return r.status, json.loads(raw)
        finally:
            conn.close()
    data = {"action":"save","provider":"financial-datasets","api_key":credential}
    from ict_smc_quant import mcp_gateway
    seen = []
    async def simulated_discovery(broker, *, approved):
        assert approved is True
        assert broker.resolve(trusted_adapter=sb.FINANCIAL_DATASETS_ADAPTER,
                              provider=sb.FINANCIAL_DATASETS_PROVIDER,scope="market_data")==credential
        seen.append(True)
        return {"tools":[{"name":credential}],"execution_authorized":False}
    monkeypatch.setattr(mcp_gateway,"discover_financial_datasets",simulated_discovery)
    try:
        assert request("GET")[1]["providers"][0]["state"] == "missing"
        assert request("POST",payload=data,headers={"Origin":"https://other.invalid"})[0] == 403
        assert request("POST",payload=data)[0] == 403
        assert request("POST",payload={**data,"url":"https://other.invalid"},headers={"Origin":origin})[0] == 400
        assert request("POST",payload={**data,"provider":"arbitrary"},headers={"Origin":origin})[0] == 400
        assert vault.values == {}
        assert request("POST",payload=data,headers={"Origin":origin})[1]["providers"][0]["state"] == "stored"
        assert request("GET")[1]["providers"][0]["authentication_verified"] is False
        assert sb.provider_key_broker(vault).key_status()[0]["state"] == "stored"
        assert request("POST",payload={"action":"discover","provider":"financial-datasets","approved":False},headers={"Origin":origin})[0] == 403
        assert seen == []
        with state.provider_key_lock:
            assert request("GET")[0] == 409
            assert request("POST",payload=data,headers={"Origin":origin})[0] == 409
        response = request("POST",payload={"action":"discover","provider":"financial-datasets","approved":True},headers={"Origin":origin})[1]
        assert response["discovery"] == {"status":"discovery_ready","tools_advertised":1}
        assert response["execution_authorized"] is False
        assert seen == [True]
        assert request("GET","/api/provider-keys?api_key=fixture")[0] == 400
        assert request("POST",payload={"action":"forget","provider":"financial-datasets"},headers={"Origin":origin})[1]["providers"][0]["state"] == "missing"
        assert vault.values == {}
        assert credential.encode() not in (tmp_path / "telemetry.sqlite3").read_bytes()
    finally:
        server.shutdown(); server.server_close(); thread.join(timeout=2); state.tasks.close()


def test_managed_key_actual_sdk_discovery_only_to_bound_endpoint(monkeypatch):
    import asyncio
    import json
    from dataclasses import replace
    from ict_smc_quant import mcp_gateway as gateway
    pytest.importorskip("mcp")
    monkeypatch.delenv(sb.FINANCIAL_DATASETS_ENV, raising=False)
    broker = sb.provider_key_broker(Vault())
    broker.save_key("financial-datasets", "local-fixture-key")
    exact = gateway.FINANCIAL_DATASETS_SERVER
    requests = []
    http = gateway._http_library()
    original = gateway._http_client
    async def handler(request):
        requests.append(str(request.url))
        assert request.headers["X-API-KEY"] == "local-fixture-key"
        data = json.loads(request.content)
        if "id" not in data:
            return http.Response(202)
        if data["method"] == "initialize":
            result = {"protocolVersion":data["params"]["protocolVersion"], "capabilities":{"tools":{}},
                      "serverInfo":{"name":"fixture","version":"1"}}
        else:
            assert data["method"] == "tools/list"
            result = {"tools":[]}
        return http.Response(200,json={"jsonrpc":"2.0","id":data["id"],"result":result})
    monkeypatch.setattr(gateway,"_http_client",lambda h,c,headers:original(h,c,headers,transport=http.MockTransport(handler)))
    with pytest.raises(PermissionError):
        asyncio.run(gateway.discover_financial_datasets(broker,approved=False))
    wrong = replace(exact,url="https://example.invalid/api",auth_header="Authorization")
    with pytest.raises(PermissionError):
        asyncio.run(gateway.discover(wrong,approved=True,approved_server=wrong,provider_keys=broker))
    assert requests == []
    assert asyncio.run(gateway.discover_financial_datasets(broker,approved=True))["execution_authorized"] is False
    assert requests and set(requests) == {exact.url}


def test_cli_prompts_missing_key_and_does_not_discover_without_approval(monkeypatch, capsys):
    import sys
    from ict_smc_quant import broker_cli, mcp_gateway
    monkeypatch.delenv(sb.FINANCIAL_DATASETS_ENV, raising=False)
    broker = sb.provider_key_broker(Vault())
    monkeypatch.setattr(sys.stdin,"isatty",lambda:True)
    monkeypatch.setattr(broker_cli,"getpass",lambda _: "hidden-fixture")
    monkeypatch.setattr("builtins.input",lambda _: "n")
    monkeypatch.setattr(mcp_gateway,"discover_financial_datasets",lambda *a,**k:pytest.fail("network attempted"))
    assert broker_cli.discover_provider_interactive(broker=broker)==0
    assert broker.key_status()[0]["state"]=="stored"
    assert "hidden-fixture" not in capsys.readouterr().out
