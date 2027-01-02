"""Public diagnostic command contracts; all terminal/key input is inert."""
import getpass
import json
import sys
import warnings
from unittest.mock import Mock

import pytest

from ict_smc_quant import broker_cli, mt5_diagnostics, mt5_mcp

CANARY = "private-diagnostic-fixture-do-not-print"


def invoke(monkeypatch, capsys, *args):
    monkeypatch.setattr(sys, "argv", ["ict-smc-broker", *args])
    with pytest.raises(SystemExit) as exc:
        broker_cli.main()
    out = capsys.readouterr()
    assert CANARY not in out.out + out.err
    assert "Traceback" not in out.out + out.err
    return exc.value.code, out.out, out.err


@pytest.fixture
def backends(monkeypatch):
    mcp = Mock()
    ipc = Mock()
    hidden = Mock(return_value=CANARY)
    visible = Mock(return_value=CANARY)
    monkeypatch.setattr(mt5_mcp, "diagnose_native_mcp", mcp)
    monkeypatch.setattr(mt5_diagnostics, "diagnose_ipc", ipc)
    monkeypatch.setattr(broker_cli, "getpass", hidden)
    monkeypatch.setattr("builtins.input", visible)
    return ipc, mcp, hidden, visible


@pytest.mark.parametrize("timeout", ["0", "999", "60001", "nan"])
def test_ipc_invalid_timeout_before_backend(monkeypatch, capsys, backends, timeout):
    ipc, mcp, hidden, visible = backends
    code, _, err = invoke(monkeypatch, capsys, "diagnose", "--timeout-ms", timeout)
    assert code == 2 and "timeout" in err
    for op in backends:
        op.assert_not_called()


@pytest.mark.parametrize("port", ["0", "65536", "-1", "nan"])
def test_mcp_invalid_port_before_prompt(monkeypatch, capsys, backends, port):
    code, _, err = invoke(monkeypatch, capsys, "diagnose-mcp", "--mcp-port", port)
    assert code == 2 and "port" in err
    for op in backends:
        op.assert_not_called()


@pytest.mark.parametrize("status,expected", [
    ("ipc_demo_ready", 0), ("ipc_failed", 4),
    ("package_unavailable", 4), ("ipc_connected_account_unverified", 4),
])
@pytest.mark.parametrize("timeout", [1000, 60000])
def test_ipc_exact_arguments_and_status(monkeypatch, capsys, backends, status, expected, timeout):
    ipc, mcp, hidden, visible = backends
    result = mt5_diagnostics.IPCDiagnostic(status, "3.10", 64)
    ipc.return_value = result
    code, out, err = invoke(monkeypatch, capsys, "diagnose", "--terminal-path",
                            "fixture-terminal.exe", "--timeout-ms", str(timeout))
    assert code == expected and not err and json.loads(out) == result.as_dict()
    ipc.assert_called_once_with(terminal_path="fixture-terminal.exe", timeout_ms=timeout)
    for op in (mcp, hidden, visible):
        op.assert_not_called()


@pytest.mark.parametrize("visible_mode", [False, True])
@pytest.mark.parametrize("status,expected", [
    ("mcp_discovery_ready", 0), ("mcp_auth_failed", 4),
    ("mcp_unavailable", 4), ("invalid_local_configuration", 4),
])
def test_mcp_exact_prompt_backend_and_status(monkeypatch, capsys, backends, visible_mode, status, expected):
    ipc, mcp, hidden, visible = backends
    result = {"status": status, "order_authority": False, "http_status": 401 if status == "mcp_auth_failed" else None}
    mcp.return_value = result
    args = ["--show-password"] if visible_mode else []
    code, out, err = invoke(monkeypatch, capsys, "diagnose-mcp", "--mcp-port", "12345", *args)
    assert code == expected and not err
    assert "No account operations or tool calls" in out
    assert json.loads(out[out.index("{"):]) == result
    mcp.assert_called_once_with(port=12345, api_key=CANARY)
    ipc.assert_not_called()
    (visible if visible_mode else hidden).assert_called_once()
    (hidden if visible_mode else visible).assert_not_called()


def test_hidden_warning_stops_before_fallback(monkeypatch, capsys, backends):
    ipc, mcp, hidden, visible = backends
    def fallback(message):
        warnings.warn(CANARY, getpass.GetPassWarning)
        return visible(message)
    hidden.side_effect = fallback
    code, out, err = invoke(monkeypatch, capsys, "diagnose-mcp")
    assert code == 4 and "hidden" in out.lower() and "--show-password" in out
    assert not err
    for op in (ipc, mcp, visible):
        op.assert_not_called()


@pytest.mark.parametrize("exc", [EOFError, KeyboardInterrupt, OSError, RuntimeError])
@pytest.mark.parametrize("visible_mode", [False, True])
def test_prompt_failure_no_backend(monkeypatch, capsys, backends, exc, visible_mode):
    ipc, mcp, hidden, visible = backends
    (visible if visible_mode else hidden).side_effect = exc(CANARY)
    try:
        code, out, err = invoke(monkeypatch, capsys, "diagnose-mcp",
                                *(["--show-password"] if visible_mode else []))
    except KeyboardInterrupt:
        pytest.fail("unhandled prompt cancellation")
    assert code == 4 and "no trade authority" in out.lower() and not err
    for op in (ipc, mcp, hidden if visible_mode else visible):
        op.assert_not_called()


@pytest.mark.parametrize("command,backend_index", [("diagnose", 0), ("diagnose-mcp", 1)])
@pytest.mark.parametrize("exc", [ValueError, RuntimeError, OSError, KeyboardInterrupt])
def test_backend_exception_redacted(monkeypatch, capsys, backends, command, backend_index, exc):
    backends[backend_index].side_effect = exc(CANARY)
    try:
        code, out, err = invoke(monkeypatch, capsys, command)
    except KeyboardInterrupt:
        pytest.fail("unhandled diagnostic cancellation")
    assert code == 4 and "no trade authority" in out.lower() and not err


@pytest.mark.parametrize("command,backend_index,status", [
    ("diagnose", 0, "ipc_demo_ready"), ("diagnose-mcp", 1, "mcp_discovery_ready"),
])
def test_invalid_json_reports_failure_not_partial_result(monkeypatch, capsys, backends, command, backend_index, status):
    payload = {"status": status, "order_authority": False, "invalid": float("nan")}
    backends[backend_index].return_value = (
        mt5_diagnostics.IPCDiagnostic(status, "3.10", 64, terminal_build=float("nan"))
        if backend_index == 0 else payload
    )
    code, out, err = invoke(monkeypatch, capsys, command)
    assert code == 4 and "NaN" not in out and "no trade authority" in out.lower() and not err


@pytest.mark.parametrize("invalid", [None, {}, {"status": "mcp_discovery_ready", "order_authority": True}])
def test_invalid_mcp_result_fails_before_print(monkeypatch, capsys, backends, invalid):
    backends[1].return_value = invalid
    code, out, err = invoke(monkeypatch, capsys, "diagnose-mcp")
    assert code == 4 and "no trade authority" in out.lower() and "{" not in out and not err
