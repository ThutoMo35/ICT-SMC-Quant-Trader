"""Read-only terminal discover CLI projects only complete, typed receipts."""
import copy
import json
import sys
from unittest.mock import Mock

import pytest

from ict_smc_quant import broker_cli, terminal_inventory as inventory

PRIVATE = "private-fixture-secret"
SCOPE = "running_known_executable_names_and_local_install_hints"


def terminal(**changes):
    r = dict(platform="MT5", state="running", pid=123,
             executable_path=r"D:\MetaTrader 5\terminal64.exe",
             executable_name="terminal64.exe", platform_evidence="file_version_metadata",
             publisher_label="MetaQuotes", broker_name=None, account_mode="unknown",
             execution_authorized=False)
    r.update(changes)
    return r


def receipt(status="observed", rows=None, **changes):
    r = dict(status=status, terminals=[terminal()] if rows is None else rows,
             execution_authorized=False, observed_at="2027-01-01T22:00:00+00:00",
             scope=SCOPE)
    r.update(changes)
    return r


def hint(**changes):
    r = dict(platform="MT5", server_name="MetaQuotes-Demo", broker_name=None,
             account_mode="demo_reported", evidence="local_native_heartbeat_unattested",
             instance_pid=None, execution_authorized=False)
    r.update(changes)
    return r


def invoke(monkeypatch, capsys, report, native=None):
    d = Mock(return_value=report)
    n = Mock(return_value=native)
    if isinstance(report, BaseException):
        d.side_effect = report
    if isinstance(native, BaseException):
        n.side_effect = native
    monkeypatch.setattr(inventory, "discover_terminals", d)
    monkeypatch.setattr(inventory, "native_server_hint", n)
    monkeypatch.setattr(sys, "argv", ["ict-smc-broker", "discover"])
    try:
        try:
            broker_cli.main()
            code = 0
        except SystemExit as exc:
            code = exc.code
    except KeyboardInterrupt:
        pytest.fail("unhandled CLI interrupt")
    captured = capsys.readouterr()
    assert PRIVATE not in captured.out + captured.err
    assert not captured.err
    value = json.loads(captured.out, parse_constant=lambda v: pytest.fail("nonfinite JSON"))
    return code, value, d, n


def assert_failed(result):
    code, value, _, _ = result
    assert code == 4
    assert set(value) == {"status", "terminals", "execution_authorized",
                          "observed_at", "scope", "native_server_hint"}
    assert value["status"] == "unavailable"
    assert value["terminals"] == []
    assert value["execution_authorized"] is False
    assert value["native_server_hint"] is None


@pytest.mark.parametrize("exc", [OSError(PRIVATE), RuntimeError(PRIVATE),
                                 ValueError(PRIVATE), KeyboardInterrupt()])
@pytest.mark.parametrize("where", ["inventory", "hint"])
def test_interrupt_or_exception_returns_safe_machine_readable_failure(monkeypatch, capsys, where, exc):
    r = invoke(monkeypatch, capsys, exc if where == "inventory" else receipt(),
               exc if where == "hint" else None)
    assert_failed(r)
    if where == "inventory":
        r[3].assert_not_called()


@pytest.mark.parametrize("bad", [
    None, [], {}, receipt(status="ready"), receipt(execution_authorized=True),
    receipt(execution_authorized=0), receipt(scope="trade"),
    receipt(scope=PRIVATE), receipt(observed_at=float("nan")),
    receipt(observed_at="not-a-timestamp"), receipt(observed_at="2027-01-01"),
    receipt(observed_at="2027-01-01T22:00:00-03:00"),
    receipt(rows={}), receipt(rows=[None]), receipt(rows=[terminal()] * 129),
    receipt(status="unsupported_host"), receipt(status="unavailable"),
    receipt(rows=[terminal(), terminal()]), receipt(secret=PRIVATE),
    receipt(rows=[terminal(state="installed_not_running",pid=None)]*2),
    receipt(rows=[terminal(),terminal(state="installed_not_running",pid=None)]),
])
def test_invalid_inventory_rejected_before_native_hint(monkeypatch, capsys, bad):
    r = invoke(monkeypatch, capsys, bad, hint())
    assert_failed(r)
    r[3].assert_not_called()


@pytest.mark.parametrize("bad", [
    terminal(execution_authorized=True), terminal(execution_authorized=0),
    terminal(broker_name=PRIVATE), terminal(account_mode="live"),
    terminal(platform="MT6"), terminal(platform_evidence="unverified"),
    terminal(platform="unknown"), terminal(pid=True), terminal(pid=-1),
    terminal(pid=None), terminal(pid=2**32), terminal(state="installed_not_running"),
    terminal(state="installed_running_unknown", pid=None),
    terminal(executable_path=r"\\untrusted\terminal64.exe"),
    terminal(executable_path=r"D:\other.exe"), terminal(executable_name="terminal.exe"),
    terminal(executable_name="rogue.exe"), terminal(publisher_label="a\nb"),
    terminal(publisher_label=float("inf")), terminal(password=PRIVATE),
    terminal(state="installed_not_running", pid=None, executable_path=None),
])
def test_invalid_nested_terminal_rejected(monkeypatch, capsys, bad):
    assert_failed(invoke(monkeypatch, capsys, receipt(rows=[bad])))


@pytest.mark.parametrize("bad", [
    [], {}, hint(execution_authorized=True), hint(execution_authorized=0),
    hint(platform="MT4"), hint(account_mode="demo"), hint(evidence="verified"),
    hint(broker_name=PRIVATE), hint(instance_pid=123), hint(server_name=None),
    hint(server_name=""), hint(server_name="a\nb"), hint(server_name=float("nan")),
    hint(login=PRIVATE),
])
def test_invalid_hint_rejected_without_reporting_ready(monkeypatch,capsys,bad):
    assert_failed(invoke(monkeypatch,capsys,receipt(),bad))


@pytest.mark.parametrize("status,rows,native", [
    ("observed", [terminal()], hint()),
    ("observed", [terminal(),terminal(pid=124)], None),
    ("observed", [], None),
    ("observed", [terminal(platform="unknown", platform_evidence="unverified",
                           executable_path=None,publisher_label=None)], None),
    ("observed", [terminal(state="installed_not_running",pid=None)], None),
    ("partial", [terminal(state="installed_running_unknown",pid=None)], hint()),
    ("unsupported_host", [], None),
    ("unavailable", [], hint()),
])
def test_known_non_authorizing_receipt_preserves_existing_wire_and_exit(monkeypatch,capsys,status,rows,native):
    original=receipt(status,rows)
    before=copy.deepcopy(original)
    code,value,d,n=invoke(monkeypatch,capsys,original,native)
    assert code==0
    assert value==dict(before,native_server_hint=native)

    d.assert_called_once_with()
    n.assert_called_once_with()


def test_actual_inventory_parser_contract_passes_cli(monkeypatch,capsys):
    from types import SimpleNamespace
    rows=[dict(path=r"C:\MT4\terminal.exe", pid=None, name="terminal.exe",
               product="MetaTrader 4", description=None, publisher=None),
          dict(path=r"D:\MT5\terminal64.exe", pid=1, name="terminal64.exe",
               product="MetaTrader 5", description="MetaTrader 5", publisher="MetaQuotes"),
          dict(path=None, pid=2, name="terminal64.exe", product=None,
               description=None,publisher=None)]
    original=inventory.discover_terminals(windows=True,runner=lambda *a,**kw:
        SimpleNamespace(stdout=json.dumps(dict(rows=rows,incomplete=True))))
    code,value,_,_=invoke(monkeypatch,capsys,original)
    assert code==0 and value["status"]=="partial" and len(value["terminals"])==3


def test_unsupported_host_cannot_emit_native_hint(monkeypatch,capsys):
    assert_failed(invoke(monkeypatch,capsys,receipt("unsupported_host",[]),hint()))


def test_valid_receipt_is_not_mutated(monkeypatch,capsys):
    original=receipt()
    before=copy.deepcopy(original)
    assert invoke(monkeypatch,capsys,original,hint())[0]==0
    assert original == before
