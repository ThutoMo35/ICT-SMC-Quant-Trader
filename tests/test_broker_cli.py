from ict_smc_quant import broker_cli


def test_mt4_is_rejected_before_password_or_keyring(monkeypatch, capsys):
    prompts = iter(["MT4"])
    monkeypatch.setattr("builtins.input", lambda _prompt: next(prompts))
    monkeypatch.setattr(
        broker_cli, "OSKeyringSecretProvider",
        lambda: (_ for _ in ()).throw(AssertionError("keyring must not be initialized")),
    )

    assert broker_cli.connect_interactive() == 3
    output = capsys.readouterr().out
    assert "not available yet" in output
    assert "No password was requested or stored" in output


def test_invalid_terminal_returns_usage_error(monkeypatch, capsys):
    monkeypatch.setattr("builtins.input", lambda _prompt: "MT6")
    assert broker_cli.connect_interactive() == 2
    assert "Choose MT5 or MT4" in capsys.readouterr().out


def test_main_returns_connection_exit_code(monkeypatch):
    monkeypatch.setattr(broker_cli, "connect_interactive", lambda: 4)
    assert broker_cli.main(["connect"]) == 4


def test_main_handles_eof_without_traceback(monkeypatch, capsys):
    monkeypatch.setattr(
        broker_cli, "connect_interactive",
        lambda: (_ for _ in ()).throw(EOFError()),
    )
    assert broker_cli.main(["connect"]) == 130
    assert "Connection cancelled" in capsys.readouterr().out


def test_main_handles_keyboard_interrupt(monkeypatch, capsys):
    monkeypatch.setattr(
        broker_cli, "connect_interactive",
        lambda: (_ for _ in ()).throw(KeyboardInterrupt()),
    )
    assert broker_cli.main(["connect"]) == 130
    assert "Connection cancelled" in capsys.readouterr().out


def test_cli_help_exits_cleanly():
    try:
        broker_cli.main(["--help"])
    except SystemExit as exc:
        assert exc.code == 0
    else:
        raise AssertionError("--help must exit after printing usage")
