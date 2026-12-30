"""No external network, real secrets, or subprocesses."""
import asyncio
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest

from ict_smc_quant import mcp_gateway as gateway

HTTP = gateway.MCPServer(
    "market-data", "streamable_http", url="https://example.invalid/api",
    token_env="FIXTURE_MCP_TOKEN",
)
KEY = gateway.MCPServer(
    "financial-data", "streamable_http",
    url="https://mcp.financialdatasets.ai/api",
    token_env="FIXTURE_MCP_KEY", auth_header="X-API-KEY",
)
STDIO = gateway.MCPServer(
    "local-data", "stdio", command=str(Path.cwd() / "fixture-server"),
    args=("--read-only",), token_env="FIXTURE_MCP_TOKEN",
)


class NoSecrets(dict):
    def __getitem__(self, key):
        raise AssertionError("environment read before approval")


@pytest.mark.parametrize("config,allowed", [
    (HTTP, None),
    (replace(HTTP, url="https://other.invalid/api"), HTTP),
    (replace(HTTP, url="https://example.invalid/other"), HTTP),
    (replace(HTTP, url="https://example.invalid:444/api"), HTTP),
    (replace(HTTP, token_env="OTHER_SECRET"), HTTP),
    (replace(HTTP, name="different"), HTTP),
    (replace(STDIO, command=str(Path.cwd() / "other-server")), STDIO),
    (replace(STDIO, args=("--write",)), STDIO),
    (replace(STDIO, token_env="OTHER_SECRET"), STDIO),
    (replace(KEY, token_env="OTHER_SECRET"), KEY),
])
def test_mismatch_rejected_before_env_lookup(monkeypatch, config, allowed):
    monkeypatch.setattr(gateway, "os", SimpleNamespace(
        environ=NoSecrets(), path=gateway.os.path))
    with pytest.raises(PermissionError):
        asyncio.run(gateway.discover(config, approved=True, approved_server=allowed))


def test_exact_server_requires_explicit_approval(monkeypatch):
    monkeypatch.setattr(gateway, "os", SimpleNamespace(
        environ=NoSecrets(), path=gateway.os.path))
    with pytest.raises(PermissionError):
        asyncio.run(gateway.discover(HTTP, approved=False, approved_server=HTTP))


@pytest.mark.parametrize("config", [
    replace(HTTP, url="https://user:pass@example.invalid/api"),
    replace(HTTP, url="http://example.invalid/api"),
    replace(HTTP, url="https://example.invalid/api#fragment"),
    replace(HTTP, url="https://example.invalid/api?token=secret"),
    replace(HTTP, url="https://example.invalid/api\n"),
    replace(KEY, url="https://example.invalid/api"),
    replace(STDIO, command="fixture-server"),
    replace(STDIO, token_env="PATH"),
    replace(STDIO, args=["--read-only"]),
])
def test_invalid_configuration_rejected(config):
    with pytest.raises(ValueError):
        config.validate()


@pytest.mark.parametrize("config", [HTTP, KEY, STDIO])
def test_valid_shape(config):
    config.validate()


@pytest.fixture
def sdk_http():
    pytest.importorskip("mcp")
    return gateway._http_library()


@pytest.mark.parametrize("config", [HTTP, KEY])
def test_actual_sdk_discovery_with_synthetic_credential(monkeypatch, sdk_http, config):
    """Exercise the real SDK's initialization and tool listing with a fake transport."""
    observed = []
    sentinel = "fixture-not-a-real-secret"
    monkeypatch.setenv(config.token_env, sentinel)
    original = gateway._http_client

    async def handler(request):
        import json
        observed.append(str(request.url))
        expected = ("Bearer " if config.auth_header == "Authorization" else "") + sentinel
        assert request.headers[config.auth_header] == expected
        data = json.loads(request.content)
        if "id" not in data:
            return sdk_http.Response(202)
        if data["method"] == "initialize":
            result = {"protocolVersion": data["params"]["protocolVersion"],
                      "capabilities": {"tools": {}},
                      "serverInfo": {"name": "fixture", "version": "1"}}
        elif data["method"] == "tools/list":
            if (data.get("params") or {}).get("cursor") == "second":
                result = {"tools": [{"name": "history", "inputSchema": {"type": "object"}}]}
            else:
                result = {"tools": [{"name": "quote", "inputSchema": {"type": "object"}}],
                          "nextCursor": "second"}
        else:
            raise AssertionError("unexpected SDK message")
        return sdk_http.Response(200, json={"jsonrpc": "2.0", "id": data["id"],
                                             "result": result})

    def local_client(http, passed_config, headers):
        return original(http, passed_config, headers,
                        transport=sdk_http.MockTransport(handler))

    monkeypatch.setattr(gateway, "_http_client", local_client)
    result = asyncio.run(gateway.discover(config, approved=True,
                                          approved_server=replace(config)))
    assert result == {"server": config.name, "tools": [
        {"name": "quote", "input_schema": {"type": "object"}},
        {"name": "history", "input_schema": {"type": "object"}}],
        "execution_authorized": False}
    assert len(observed) >= 2
    assert set(observed) == {config.url}


@pytest.mark.parametrize("target", [
    "https://example.invalid/other",
    "https://other.invalid/api",
    "http://example.invalid/api",
])
@pytest.mark.parametrize("status", [301, 307, 308])
def test_real_sdk_cannot_forward_redirected_credential(monkeypatch, sdk_http, target, status):
    original = gateway._http_client
    observed = []
    monkeypatch.setenv(HTTP.token_env, "fixture-not-a-real-secret")

    async def handler(request):
        observed.append(str(request.url))
        return sdk_http.Response(status, headers={"Location": target})

    def local_client(http, passed_config, headers):
        return original(http, passed_config, headers,
                        transport=sdk_http.MockTransport(handler))

    monkeypatch.setattr(gateway, "_http_client", local_client)
    # SDKs can wrap the guard exception in an ExceptionGroup.
    with pytest.raises(Exception) as exc:
        asyncio.run(gateway.discover(HTTP, approved=True, approved_server=HTTP))

    def failures(error):
        if isinstance(error, BaseExceptionGroup):
            return [leaf for child in error.exceptions for leaf in failures(child)]
        return [error]

    assert any(isinstance(error, PermissionError) and "redirect rejected" in str(error)
               for error in failures(exc.value))
    assert observed == [HTTP.url]


def test_guard_rejects_direct_request_to_changed_path(sdk_http):
    async def handler(request):
        pytest.fail("changed URL reached transport")

    async def request():
        async with gateway._http_client(
            sdk_http, HTTP, {"Authorization": "Bearer fixture"},
            transport=sdk_http.MockTransport(handler),
        ) as client:
            await client.get("https://example.invalid/other")

    with pytest.raises(PermissionError, match="destination changed"):
        asyncio.run(request())


def test_approved_stdio_only_passes_bound_secret_and_exact_args(monkeypatch):
    from contextlib import asynccontextmanager
    mcp = pytest.importorskip("mcp")
    from mcp.client import stdio

    captured = []
    monkeypatch.setenv(STDIO.token_env, "fixture-token")
    monkeypatch.setenv("UNRELATED_FIXTURE_SECRET", "not forwarded")

    @asynccontextmanager
    async def fake_stdio(params):
        captured.append(params)
        yield (object(), object())

    class FakeSession:
        def __init__(self, *streams):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            pass

        async def initialize(self):
            pass

        async def list_tools(self, *, params=None):
            from mcp.types import ListToolsResult
            return ListToolsResult(tools=[])

    monkeypatch.setattr(stdio, "stdio_client", fake_stdio)
    monkeypatch.setattr(mcp, "ClientSession", FakeSession)
    assert asyncio.run(gateway.discover(STDIO, approved=True,
                                        approved_server=STDIO))["tools"] == []
    assert len(captured) == 1
    params = captured[0]
    assert params.command == STDIO.command and params.args == list(STDIO.args)
    assert params.env[STDIO.token_env] == "fixture-token"
    assert "UNRELATED_FIXTURE_SECRET" not in params.env


def test_unknown_sdk_fail_closed_before_secret_resolution(monkeypatch):
    pytest.importorskip("mcp")
    monkeypatch.setattr(gateway, "version", lambda _: "9.0")
    monkeypatch.setattr(gateway, "os", SimpleNamespace(
        environ=NoSecrets(), path=gateway.os.path))
    with pytest.raises(RuntimeError, match="unreviewed MCP SDK"):
        asyncio.run(gateway.discover(HTTP, approved=True, approved_server=HTTP))
