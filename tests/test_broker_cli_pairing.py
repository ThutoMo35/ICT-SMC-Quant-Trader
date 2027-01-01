"""Local pairing lifecycle with real service/adapter and inert terminal/keychain."""
from types import SimpleNamespace as NS

import pytest

from ict_smc_quant import broker_cli, broker_connection as connection


SECRET = "fixture-password-never-print"
LOGIN = "123456789"
SERVER = "MetaQuotes-Demo"


class FakeTerminal:
    ACCOUNT_TRADE_MODE_DEMO = 0
    ACCOUNT_TRADE_MODE_REAL = 2

    def __init__(self, scenario):
        self.scenario = scenario
        self.initializations = 0
        self.shutdowns = 0
        self.account_reads = 0

    def initialize(self, *args, **kwargs):
        self.initializations += 1
        assert kwargs == {"login": int(LOGIN), "server": SERVER, "password": SECRET}
        assert args == (r"C:\Program Files\MetaTrader 5\terminal64.exe",)
        if self.scenario == "initialize_error":
            raise RuntimeError("untrusted SDK detail: " + SECRET)
        if self.scenario == "initialize_cancel":
            raise KeyboardInterrupt()
        return self.scenario not in ("ipc_timeout", "ipc_shutdown_error")

    def last_error(self):
        return -10005, "untrusted error: " + SECRET

    def account_info(self):
        self.account_reads += 1
        if self.scenario == "no_account" or (self.scenario == "lost_account" and self.account_reads > 1):
            return None
        server = "Other-Demo" if self.scenario == "changed_server" and self.account_reads > 1 else SERVER
        login = int(LOGIN) + 1 if self.scenario == "changed_login" and self.account_reads > 1 else int(LOGIN)
        real = self.scenario == "real_account" or (self.scenario == "changed_mode" and self.account_reads > 1)
        return NS(login=login, server=server, company="Fixture Broker", currency="USD",
                  balance=1000, equity=1000, margin_free=1000, leverage=100,
                  trade_mode=2 if real else 0,
                  trade_allowed=False)

    def terminal_info(self):
        if self.scenario in ("discovery_error", "discovery_shutdown_error"):
            raise RuntimeError("untrusted discovery detail: " + SECRET)
        if self.scenario == "lost_terminal":
            return None
        return NS(path="fixture-terminal", connected=self.scenario != "offline_terminal")

    def shutdown(self):
        self.shutdowns += 1
        if self.scenario in ("shutdown_error", "discovery_shutdown_error", "ipc_shutdown_error"):
            raise RuntimeError("untrusted shutdown detail: " + SECRET)


@pytest.fixture
def pairing(monkeypatch):
    def setup(scenario="ok", *, visible=False, terminal="MT5", environment="demo", keychain_error=False):
        api = FakeTerminal(scenario)
        adapter = connection.MetaTrader5ReadOnlyAdapter()
        adapter._mt5 = api
        monkeypatch.setattr(broker_cli, "MetaTrader5ReadOnlyAdapter", lambda: adapter)
        stored = []
        def save(ref, secret):
            assert secret == SECRET
            if keychain_error:
                raise RuntimeError("untrusted keychain detail: " + SECRET)
            stored.append(ref)
        vault = NS(store_secret=save, get_secret=lambda ref: SECRET if ref in stored else None)
        monkeypatch.setattr(broker_cli, "OSKeyringSecretProvider", lambda: vault)
        answers = [terminal, "Fixture Broker", SERVER, LOGIN, environment,
                   r"C:\Program Files\MetaTrader 5\terminal64.exe"]
        if visible:
            answers.append(SECRET)
        answers = iter(answers)
        monkeypatch.setattr("builtins.input", lambda _: next(answers))
        def hidden(prompt):
            assert not visible
            return SECRET
        monkeypatch.setattr(broker_cli, "getpass", hidden)
        return api, adapter, stored
    return setup


@pytest.mark.parametrize("check", [False, True])
@pytest.mark.parametrize("scenario", ["initialize_error", "discovery_error", "lost_terminal",
                                      "lost_account", "changed_server", "changed_login",
                                      "changed_mode", "offline_terminal", "initialize_cancel"])
def test_failure_after_pairing_attempt_is_redacted_and_never_checks(pairing, monkeypatch, capsys, scenario, check):
    api, adapter, stored = pairing(scenario)
    monkeypatch.setattr(broker_cli, "check_interactive", lambda *a: pytest.fail("unverified check"))
    try:
        status = broker_cli.connect_interactive(check=check)
    except KeyboardInterrupt:
        pytest.fail("pairing cancellation escaped without a controlled result")
    assert status == 4
    output = capsys.readouterr().out
    assert "Handshake failed" in output
    assert SECRET not in output and LOGIN not in output
    assert "Connection state: connected_read_only" not in output
    assert api.initializations == 1 and api.shutdowns == 1
    assert not adapter._connected and len(stored) == 1


@pytest.mark.parametrize("scenario,fragment", [("ipc_timeout", "IPC timeout"),
    ("no_account", "account_info unavailable"), ("real_account", "non-demo or unknown")])
def test_known_handshake_failure_retains_safe_guidance(pairing, monkeypatch, capsys, scenario, fragment):
    api, adapter, _ = pairing(scenario)
    monkeypatch.setattr(broker_cli, "check_interactive", lambda *a: pytest.fail("unverified check"))
    assert broker_cli.connect_interactive(check=True) == 4
    output = capsys.readouterr().out
    assert fragment in output and SECRET not in output and LOGIN not in output
    assert api.shutdowns == 1 and not adapter._connected


@pytest.mark.parametrize("visible", [False, True])
def test_successful_read_only_connection_masks_identity_and_disconnects(pairing, monkeypatch, capsys, visible):
    api, adapter, stored = pairing(visible=visible)
    monkeypatch.setattr(broker_cli, "check_interactive", lambda *a: pytest.fail("unexpected check"))
    assert broker_cli.connect_interactive(show_password=visible) == 0
    out = capsys.readouterr().out
    assert "Connection state: connected_read_only" in out
    assert "Account: *****6789" in out and LOGIN not in out and SECRET not in out
    assert "Access mode: READ ONLY" in out
    assert api.shutdowns == 1 and not adapter._connected and len(stored) == 1


@pytest.mark.parametrize("status", [0, 5])
def test_verified_hypothetical_check_preserves_return_code_and_disconnects(pairing, monkeypatch, tmp_path, status):
    api, adapter, _ = pairing()
    seen = []
    def check(selected, config, folder):
        assert selected is adapter and selected._connected
        assert config.login == LOGIN and config.account_label == "demo"
        seen.append(folder)
        return status
    monkeypatch.setattr(broker_cli, "check_interactive", check)
    assert broker_cli.connect_interactive(check=True, state_dir=tmp_path) == status
    assert seen == [tmp_path] and api.shutdowns == 1 and not adapter._connected


def test_unexpected_check_failure_does_not_echo_or_leave_connection(pairing, monkeypatch, capsys):
    api, adapter, _ = pairing()
    def check(*args):
        raise RuntimeError("untrusted check detail: " + SECRET)
    monkeypatch.setattr(broker_cli, "check_interactive", check)
    assert broker_cli.connect_interactive(check=True) == 5
    output = capsys.readouterr().out
    assert "check unavailable" in output.lower() and SECRET not in output
    assert api.shutdowns == 1 and not adapter._connected


@pytest.mark.parametrize("check", [False, True])
def test_disconnect_failure_returns_nonzero_without_sdk_details(pairing, monkeypatch, capsys, check):
    api, _, _ = pairing("shutdown_error")
    monkeypatch.setattr(broker_cli, "check_interactive", lambda *a: 0)
    assert broker_cli.connect_interactive(check=check) == 4
    output = capsys.readouterr().out
    assert "disconnect" in output.lower() and SECRET not in output
    assert api.shutdowns == 1


def test_mt4_unavailable_has_static_guidance_and_no_mt5_initialization(pairing, capsys):
    api, _, _ = pairing(terminal="MT4")
    assert broker_cli.connect_interactive() == 4
    assert "MT4 handshake is not yet available" in capsys.readouterr().out
    assert api.initializations == 0


def test_keychain_failure_cancels_before_terminal(pairing, capsys):
    api, _, stored = pairing(keychain_error=True)
    assert broker_cli.connect_interactive() == 3
    output = capsys.readouterr().out
    assert "Secure keychain storage failed" in output and SECRET not in output
    assert api.initializations == 0 and not stored


@pytest.mark.parametrize("scenario", ["discovery_shutdown_error", "ipc_shutdown_error"])
def test_failure_cleanup_unconfirmed_is_explicit_and_not_retried(pairing, monkeypatch, capsys, scenario):
    api, _, _ = pairing(scenario)
    monkeypatch.setattr(broker_cli, "check_interactive", lambda *a: pytest.fail("unverified check"))
    assert broker_cli.connect_interactive(check=True) == 4
    output = capsys.readouterr().out
    assert "disconnect could not be confirmed" in output and SECRET not in output
    assert api.initializations == api.shutdowns == 1


def test_terminal_missing_diagnostic_does_not_retain_raw_sdk_details(pairing):
    api, adapter, _ = pairing("lost_terminal")
    adapter._connected = True
    result = adapter.discover()
    assert not result.installed and not result.logged_in
    assert "IPC timeout" in result.details and SECRET not in result.details
    adapter.disconnect()
