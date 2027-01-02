import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace

import pytest

from ict_smc_quant.broker_connection import (
    BrokerConnectionConfig, MetaTrader5ReadOnlyAdapter, TerminalKind, locate_broker,
)
from ict_smc_quant.broker_cli import connect_interactive
from ict_smc_quant.mt5_diagnostics import diagnose_ipc
from ict_smc_quant.mt5_mcp import diagnose_native_mcp, _read_only_allowlist


class FakeMT5:
    __version__ = "5.0.fixture"
    ACCOUNT_TRADE_MODE_DEMO = 0

    def __init__(self, ok=False, mode=0):
        self.ok = ok
        self.mode = mode
        self.calls = []
        self.closed = 0

    def initialize(self, *args, **kwargs):
        self.calls.append((args, kwargs))
        return self.ok

    def last_error(self):
        return -10005, "sensitive fixture details"

    def shutdown(self):
        self.closed += 1

    def version(self):
        return 500, 6416, "fixture"

    def terminal_info(self):
        return SimpleNamespace(connected=True)

    def account_info(self):
        return SimpleNamespace(trade_mode=self.mode, login=999, balance=123456)


def test_credential_free_timeout_is_not_auth_failure():
    m = FakeMT5()
    result = diagnose_ipc(terminal_path="terminal64.exe", mt5=m)
    assert result.status == "ipc_failed" and result.error_code == -10005
    assert "diagnose-mcp" in result.guidance
    assert "sensitive" not in str(result.as_dict())
    assert m.calls == [(("terminal64.exe",), {"timeout": 15000})]
    assert m.closed == 1 and not result.order_authority


@pytest.mark.parametrize("mode,expected", [(0, "ipc_demo_ready"), (2, "ipc_connected_account_unverified")])
def test_demo_mode_is_separate_from_ipc(mode, expected):
    m = FakeMT5(ok=True, mode=mode)
    result = diagnose_ipc(mt5=m)
    assert result.status == expected and result.terminal_build == 6416
    assert result.demo_account == (mode == 0)
    assert "123456" not in str(result.as_dict())
    assert "999" not in str(result.as_dict())
    assert m.closed == 1 and not result.order_authority


def test_unrecognized_mode_constant_is_not_demo():
    m = FakeMT5(ok=True, mode=None)
    m.ACCOUNT_TRADE_MODE_DEMO = None
    assert not diagnose_ipc(mt5=m).demo_account


def test_timeout_bounds():
    m = FakeMT5()
    with pytest.raises(ValueError):
        diagnose_ipc(mt5=m, timeout_ms=0)
    assert not m.calls


def test_metatrader_leaves_no_half_open_connection_and_guides_timeout():
    m = FakeMT5()
    adapter = MetaTrader5ReadOnlyAdapter()
    adapter._mt5 = m
    config = BrokerConnectionConfig(TerminalKind.MT5, "MetaQuotes", "MetaQuotes-Demo",
                                    "123", "opaque", terminal_path="terminal64.exe", account_label="demo")
    vault = SimpleNamespace(get_secret=lambda ref: "sensitive-fixture")
    with pytest.raises(RuntimeError, match="IPC timeout") as exc:
        adapter.connect_read_only(config, vault)
    assert "sensitive" not in str(exc.value)
    assert m.closed == 1 and not adapter._connected
    assert len(m.calls) == 1 and m.calls[0][0] == ("terminal64.exe",)


@pytest.mark.parametrize("server,mode", [("demo","demo"), ("MetaQuotes-Demo","live")])
def test_invalid_selection_fails_before_password(server, mode):
    adapter = MetaTrader5ReadOnlyAdapter()
    m = FakeMT5()
    adapter._mt5 = m
    config = BrokerConnectionConfig(TerminalKind.MT5,"MetaQuotes",server,"123","opaque",account_label=mode)
    with pytest.raises((RuntimeError, ValueError)):
        adapter.connect_read_only(config,None)
    assert not m.calls


def test_cli_rejects_environment_label_before_password(monkeypatch, capsys):
    inputs = iter(["MT5", "MetaQuotes-demo", "demo"])
    monkeypatch.setattr("builtins.input", lambda _: next(inputs))
    assert connect_interactive() == 2
    assert "not a server" in capsys.readouterr().out
    assert locate_broker("MetaQuotes-demo")[0].profile.broker_id == "metaquotes_demo"


@pytest.mark.parametrize("name", ["trade_send_market_order", "trade_modify_sl_tp", "shell", "chart_add_expert", "surprise"])
def test_native_mcp_explicit_data_allowlist(name):
    with pytest.raises(ValueError):
        _read_only_allowlist(name)


@pytest.mark.parametrize("auth,stream", [(True,False),(True,True),(False,False)])
def test_native_mcp_real_local_http_handshake_no_tool_calls(auth, stream):
    observed = []
    key = "fixture-key"
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args): pass
        def do_DELETE(self):
            observed.append(("DELETE", self.path))
            assert self.headers["Mcp-Session-Id"] == "fixture-session"
            self.send_response(204)
            self.end_headers()
        def do_POST(self):
            msg = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            method = msg["method"]
            observed.append((method,self.path))
            assert self.headers["Authorization"] == "Bearer " + key
            if not auth:
                self.send_response(401)
                self.end_headers()
                return
            if method == "notifications/initialized":
                assert self.headers["Mcp-Session-Id"] == "fixture-session"
                self.send_response(202)
                self.end_headers()
                return
            if method == "initialize":
                data = {"protocolVersion":"2025-03-26","capabilities":{"tools":{}},
                        "serverInfo":{"name":"fixture","version":"1"}}
            else:
                assert method == "tools/list"
                assert self.headers["MCP-Protocol-Version"] == "2025-03-26"
                data = {"tools":[{"name":"get_trading_account_info"},{"name":"get_chart_history"},{"name":"trade_send_market_order"}]}
            body = json.dumps({"jsonrpc":"2.0","id":msg["id"],"result":data}).encode()
            if stream:
                body = b"event: message\ndata: " + body + b"\n\n"
            self.send_response(200)
            if method == "initialize":
                self.send_header("Mcp-Session-Id","fixture-session")
            self.send_header("Content-Type","text/event-stream" if stream else "application/json")
            self.send_header("Content-Length",str(len(body)))
            self.end_headers()
            self.wfile.write(body)
    server = ThreadingHTTPServer(("127.0.0.1",0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        result = diagnose_native_mcp(port=server.server_port,api_key=key)
    finally:
        server.shutdown()
        server.server_close()
        thread.join()
    assert not result["order_authority"] and key not in repr(result)
    if auth:
        assert result["status"] == "mcp_discovery_ready"
        assert result["account_tool_advertised"] and result["quote_tool_advertised"]
        assert observed == [(x,"/mcp") for x in ("initialize","notifications/initialized","tools/list","DELETE")]
    else:
        assert result["status"] == "mcp_auth_failed"
        assert observed == [("initialize","/mcp")]


def test_native_mcp_cannot_use_external_address_or_header_injection():
    for port,key in [(0,"some-key"),(22346,"a\r\nInjected: b"),(True,"key")]:
        assert diagnose_native_mcp(port=port,api_key=key)["status"] == "invalid_local_configuration"
