"""Public pairing prompts: no credential storage or terminal calls on invalid input."""
import getpass
import sys
import warnings
from unittest.mock import Mock

import pytest

from ict_smc_quant import broker_cli

SECRET = "private-input-fixture-never-echo"
ANSWERS = [" MT5 ", " Fixture Broker ", " MetaQuotes-Demo ", " 123456789 ", " DEMO ", " "]
PROMPTS = ("Terminal", "Broker name", "Exact server", "Trading account login",
           "Account environment", "Terminal executable")


@pytest.fixture
def inert(monkeypatch):
    vault, mt5, mt4, service, check = (Mock() for _ in range(5))
    for name, mock in zip(("OSKeyringSecretProvider", "MetaTrader5ReadOnlyAdapter",
                           "MT4ReadOnlyBridgeAdapter", "BrokerHandshakeService",
                           "check_interactive"), (vault, mt5, mt4, service, check)):
        monkeypatch.setattr(broker_cli, name, mock)
    return vault, mt5, mt4, service, check


def invoke(monkeypatch, capsys, tmp_path, command, *flags):
    args = ["ict-smc-broker", command]
    if command == "check":
        args += ["--state-dir", str(tmp_path / "state")]
    monkeypatch.setattr(sys, "argv", args + list(flags))
    try:
        with pytest.raises(SystemExit) as exc:
            broker_cli.main()
    except KeyboardInterrupt:
        pytest.fail("unhandled pairing cancellation")
    output = capsys.readouterr()
    assert SECRET not in output.out + output.err
    assert "Traceback" not in output.out + output.err
    return exc.value.code, output.out, output.err


def assert_inert(inert, tmp_path):
    for mock in inert:
        mock.assert_not_called()
    assert not (tmp_path / "state").exists()


@pytest.mark.parametrize("command", ["connect", "check"])
@pytest.mark.parametrize("prompt_index", range(6))
@pytest.mark.parametrize("error", [EOFError, KeyboardInterrupt])
def test_cancellation_before_password(monkeypatch, capsys, tmp_path, inert, command, prompt_index, error):
    answers = iter(ANSWERS[:prompt_index])
    seen = []
    def ask(prompt):
        seen.append(prompt)
        if len(seen) == prompt_index + 1:
            raise error(SECRET)
        return next(answers)
    hidden = Mock(return_value=SECRET)
    monkeypatch.setattr("builtins.input", ask)
    monkeypatch.setattr(broker_cli, "getpass", hidden)
    code, out, err = invoke(monkeypatch, capsys, tmp_path, command)
    assert code == 4 and "cancelled" in out.lower() and not err
    assert PROMPTS[prompt_index] in seen[-1]
    hidden.assert_not_called()
    assert_inert(inert, tmp_path)


@pytest.mark.parametrize("command", ["connect", "check"])
@pytest.mark.parametrize("visible", [False, True])
@pytest.mark.parametrize("error", [EOFError, KeyboardInterrupt, RuntimeError, OSError])
def test_password_prompt_failure(monkeypatch, capsys, tmp_path, inert, command, visible, error):
    answers = iter(ANSWERS)
    def ask(prompt):
        if "password" in prompt.lower():
            assert visible
            raise error(SECRET)
        return next(answers)
    hidden = Mock(side_effect=error(SECRET))
    monkeypatch.setattr("builtins.input", ask)
    monkeypatch.setattr(broker_cli, "getpass", hidden)
    code, out, err = invoke(monkeypatch, capsys, tmp_path, command,
                            *(["--show-password"] if visible else []))
    assert code == 4 and "cancelled" in out.lower() and not err
    assert hidden.call_count == (0 if visible else 1)
    assert_inert(inert, tmp_path)


@pytest.mark.parametrize("command", ["connect", "check"])
def test_getpass_warning_stops_before_echoed_fallback(monkeypatch, capsys, tmp_path, inert, command):
    answers = iter(ANSWERS)
    visible = Mock(side_effect=lambda _: next(answers))
    fallback = Mock(return_value=SECRET)
    def hidden(prompt):
        warnings.warn(SECRET, getpass.GetPassWarning)
        return fallback(prompt)
    monkeypatch.setattr("builtins.input", visible)
    monkeypatch.setattr(broker_cli, "getpass", hidden)
    code, out, err = invoke(monkeypatch, capsys, tmp_path, command)
    assert code == 4 and "hidden" in out.lower() and "--show-password" in out and not err
    assert visible.call_count == 6
    fallback.assert_not_called()
    assert_inert(inert, tmp_path)


@pytest.mark.parametrize("command", ["connect", "check"])
@pytest.mark.parametrize("visible", [False, True])
def test_empty_password_never_stored(monkeypatch, capsys, tmp_path, inert, command, visible):
    answers = iter(ANSWERS + ([""] if visible else []))
    monkeypatch.setattr("builtins.input", lambda _: next(answers))
    hidden = Mock(return_value="")
    monkeypatch.setattr(broker_cli, "getpass", hidden)
    code, out, err = invoke(monkeypatch, capsys, tmp_path, command,
                            *(["--show-password"] if visible else []))
    assert code == 2 and "empty" in out.lower() and not err
    assert hidden.call_count == (0 if visible else 1)
    assert_inert(inert, tmp_path)


@pytest.mark.parametrize("command,idx,value", [
    ("connect", 0, "MT6"), ("connect", 1, ""), ("connect", 2, "demo"),
    ("connect", 2, ""), ("connect", 3, ""), ("connect", 4, "live"),
    ("connect", 4, "invalid"), ("check", 0, "MT4"), ("check", 4, "unknown"),
])
def test_invalid_selection_never_reads_password(monkeypatch, capsys, tmp_path, inert, command, idx, value):
    answers = list(ANSWERS)
    answers[idx] = value
    answers = iter(answers)
    monkeypatch.setattr("builtins.input", lambda _: next(answers))
    hidden = Mock(return_value=SECRET)
    monkeypatch.setattr(broker_cli, "getpass", hidden)
    code, _, err = invoke(monkeypatch, capsys, tmp_path, command)
    assert code == 2 and not err
    hidden.assert_not_called()
    assert_inert(inert, tmp_path)


@pytest.mark.parametrize("command", ["connect", "check"])
def test_keychain_constructor_failure_before_adapter(monkeypatch, capsys, tmp_path, inert, command):
    answers = iter(ANSWERS)
    monkeypatch.setattr("builtins.input", lambda _: next(answers))
    monkeypatch.setattr(broker_cli, "getpass", Mock(return_value=SECRET))
    vault, *others = inert
    vault.side_effect = RuntimeError(SECRET)
    code, out, err = invoke(monkeypatch, capsys, tmp_path, command)
    assert code == 3 and "keychain" in out.lower() and not err
    vault.assert_called_once()
    for mock in others:
        mock.assert_not_called()


@pytest.mark.parametrize("command", ["connect", "check"])
@pytest.mark.parametrize("visible", [False, True])
def test_valid_inputs_preserve_exact_password_and_config(monkeypatch, capsys, tmp_path, inert, command, visible):
    from types import SimpleNamespace
    password = " " + SECRET + " "
    answers = iter(ANSWERS + ([password] if visible else []))
    monkeypatch.setattr("builtins.input", lambda _: next(answers))
    hidden = Mock(return_value=password)
    monkeypatch.setattr(broker_cli, "getpass", hidden)
    vault, mt5, mt4, service, check = inert
    service.return_value.connect.return_value = SimpleNamespace(
        state=broker_cli.ConnectionState.CONNECTED_READ_ONLY,
        account=SimpleNamespace(currency="USD", balance=1000., equity=1000.),
        message="fixture read only")
    check.return_value = 0
    code, out, err = invoke(monkeypatch, capsys, tmp_path, command,
                            *(["--show-password"] if visible else []))
    assert code == 0 and "READ ONLY" in out and "123456789" not in out and not err
    config, actual_vault = service.return_value.connect.call_args.args
    assert actual_vault is vault.return_value
    assert (config.terminal, config.broker_name, config.server_name, config.login,
            config.account_label, config.terminal_path) == (
        broker_cli.TerminalKind.MT5, "Fixture Broker", "MetaQuotes-Demo", "123456789", "demo", None)
    vault.return_value.store_secret.assert_called_once_with(config.credential_ref, password)
    assert hidden.call_count == (0 if visible else 1)
    service.return_value.disconnect.assert_called_once_with(config.terminal)
    if command == "check":
        check.assert_called_once_with(mt5.return_value, config, tmp_path / "state")
    else:
        check.assert_not_called()


@pytest.mark.parametrize("command", ["connect", "check"])
@pytest.mark.parametrize("name", ["locate_broker", "BrokerConnectionConfig"])
def test_precredential_local_setup_failure(monkeypatch, capsys, tmp_path, inert, command, name):
    answers = iter(ANSWERS)
    monkeypatch.setattr("builtins.input", lambda _: next(answers))
    hidden = Mock(return_value=SECRET)
    monkeypatch.setattr(broker_cli, "getpass", hidden)
    monkeypatch.setattr(broker_cli, name, Mock(side_effect=RuntimeError(SECRET)))
    code, out, err = invoke(monkeypatch, capsys, tmp_path, command)
    assert code == 4 and "cancelled" in out.lower() and not err
    hidden.assert_not_called()
    assert_inert(inert, tmp_path)


@pytest.mark.parametrize("command", ["connect", "check"])
def test_interrupted_keychain_write_is_not_followed_by_pairing(monkeypatch, capsys, tmp_path, inert, command):
    answers = iter(ANSWERS)
    monkeypatch.setattr("builtins.input", lambda _: next(answers))
    monkeypatch.setattr(broker_cli, "getpass", Mock(return_value=SECRET))
    vault, *others = inert
    vault.return_value.store_secret.side_effect = KeyboardInterrupt(SECRET)
    code, out, err = invoke(monkeypatch, capsys, tmp_path, command)
    assert code == 3 and "keychain" in out.lower() and not err
    vault.return_value.store_secret.assert_called_once()
    for mock in others:
        mock.assert_not_called()
