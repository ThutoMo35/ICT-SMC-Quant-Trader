"""The one-shot CLI must finish local setup before initiating a handshake."""
import sys
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from ict_smc_quant import broker_cli

SECRET = "private-fixture-adapter-error"
LOGIN = "123456789"


def setup(monkeypatch, platform="MT5"):
    answers = iter([platform, "Fixture Broker", "MetaQuotes-Demo", LOGIN, "demo", ""])
    monkeypatch.setattr("builtins.input", lambda _: next(answers))
    monkeypatch.setattr(broker_cli, "getpass", Mock(return_value=SECRET))
    vault, mt5, mt4, service, check = (Mock() for _ in range(5))
    for name, mock in zip(("OSKeyringSecretProvider", "MetaTrader5ReadOnlyAdapter",
                           "MT4ReadOnlyBridgeAdapter", "BrokerHandshakeService",
                           "check_interactive"), (vault, mt5, mt4, service, check)):
        monkeypatch.setattr(broker_cli, name, mock)
    service.return_value.connect.return_value = SimpleNamespace(
        state=broker_cli.ConnectionState.CONNECTED_READ_ONLY,
        account=SimpleNamespace(currency="USD", balance=1000., equity=1000.),
        message="fixture read only")
    check.return_value = 0
    return vault, mt5, mt4, service, check


def invoke(monkeypatch, capsys, tmp_path, command):
    args = ["ict-smc-broker", command]
    if command == "check":
        args += ["--state-dir", str(tmp_path / "state")]
    monkeypatch.setattr(sys, "argv", args)
    try:
        with pytest.raises(SystemExit) as exc:
            broker_cli.main()
    except KeyboardInterrupt:
        pytest.fail("unhandled constructor interruption")
    output = capsys.readouterr()
    assert SECRET not in output.out + output.err
    assert LOGIN not in output.out + output.err
    assert not output.err
    return exc.value.code, output.out


@pytest.mark.parametrize("platform,command", [("MT5","connect"), ("MT5","check"), ("MT4","connect")])
@pytest.mark.parametrize("stage", ["adapter","service"])
@pytest.mark.parametrize("error", [OSError, RuntimeError, TypeError, KeyboardInterrupt])
def test_post_storage_setup_failure_never_attempts_handshake(
    monkeypatch,capsys,tmp_path,platform,command,stage,error
):
    vault, mt5, mt4, service, check = setup(monkeypatch,platform)
    selected, other = (mt5,mt4) if platform=="MT5" else (mt4,mt5)
    factory = selected if stage=="adapter" else service
    factory.side_effect = error(SECRET)
    code,out = invoke(monkeypatch,capsys,tmp_path,command)
    assert code==4
    assert "setup" in out.lower()
    assert "Credential remains in the OS keychain" in out
    assert "READ ONLY" not in out and "Connection state:" not in out
    vault.return_value.store_secret.assert_called_once()
    assert vault.return_value.store_secret.call_args.args[1]==SECRET
    vault.return_value.get_secret.assert_not_called()
    vault.return_value.delete_secret.assert_not_called()
    selected.assert_called_once_with()
    other.assert_not_called()
    if stage=="adapter":
        service.assert_not_called()
    else:
        service.assert_called_once_with({broker_cli.TerminalKind(platform.lower()):selected.return_value})
    service.return_value.connect.assert_not_called()
    service.return_value.disconnect.assert_not_called()
    selected.return_value.connect_read_only.assert_not_called()
    selected.return_value.disconnect.assert_not_called()
    check.assert_not_called()
    assert not (tmp_path/"state").exists()


@pytest.mark.parametrize("platform,command", [("MT5","connect"), ("MT5","check"), ("MT4","connect")])
@pytest.mark.parametrize("error", [RuntimeError,KeyboardInterrupt])
def test_unselected_adapter_failure_is_irrelevant(monkeypatch,capsys,tmp_path,platform,command,error):
    vault, mt5, mt4, service, check = setup(monkeypatch,platform)
    selected, other = (mt5,mt4) if platform=="MT5" else (mt4,mt5)
    other.side_effect=error(SECRET)
    code,out=invoke(monkeypatch,capsys,tmp_path,command)
    assert code==0 and "Access mode: READ ONLY" in out
    selected.assert_called_once_with()
    other.assert_not_called()
    terminal=broker_cli.TerminalKind(platform.lower())
    service.assert_called_once_with({terminal:selected.return_value})
    config, actual_vault=service.return_value.connect.call_args.args
    assert config.terminal==terminal and config.login==LOGIN
    assert actual_vault is vault.return_value
    vault.return_value.store_secret.assert_called_once_with(config.credential_ref,SECRET)
    service.return_value.disconnect.assert_called_once_with(terminal)
    if command=="check":
        check.assert_called_once_with(selected.return_value,config,tmp_path/"state")
    else:
        check.assert_not_called()
