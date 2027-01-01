"""Native local CLI dispatch and error boundary, with no terminal or broker access."""
import json
import sys
import time

import pytest

from ict_smc_quant import (
    broker_cli, native_adaptive_check as adaptive, native_adaptive_service as service,
    native_forward_evidence as archive, native_market_snapshot as market,
    native_mt5_probe as probe, native_mt5_risk as risk,
)

CANARY = "private-fixture-content-not-for-output"
NONCE = "0123456789abcdef" * 2
TOKEN = "abcdef0123456789" * 2
SERVER = "MetaQuotes-Demo"
LOGIN = "1234"
SYMBOL = "XAUUSD.a"


def invoke(monkeypatch, capsys, command, *args):
    monkeypatch.setattr(sys, "argv", ["ict-smc-broker", command, *map(str, args)])
    try:
        with pytest.raises(SystemExit) as exc:
            broker_cli.main()
    except KeyboardInterrupt:
        pytest.fail("unhandled native CLI cancellation")
    output = capsys.readouterr()
    return exc.value.code, output.out, output.err


@pytest.fixture
def folders(tmp_path):
    common = tmp_path / "Common" / "Files"
    common.mkdir(parents=True)
    data = tmp_path / "Terminal"
    (data / "MQL5" / "Scripts").mkdir(parents=True)
    (data / "MQL5" / "Services").mkdir()
    return common, data, tmp_path / "snapshots"


# Main must call the exact protocol implementation, not the legacy fixed
# leverage checker or any trading adapter. A completed non-authorizing
# diagnostic (even a blocked or not-ready observation) is not a trade.
DISPATCH_CASES = [
    ("native-prepare", probe, "prepare", "prepare", "prepared"),
    ("native-verify", probe, "verify", "verify", "native_demo_snapshot_observed"),
    ("native-risk-prepare", risk, "prepare", "risk_prepare", "risk_probe_prepared"),
    ("native-risk-verify", risk, "verify", "verify", "native_demo_risk_observed"),
    ("native-check-prepare", adaptive, "prepare", "check_prepare", "native_check_prepared"),
    ("native-check-verify", adaptive, "verify", "verify", "blocked_quote"),
    ("native-service-install", service, "install", "risk_prepare", "native_service_installed"),
    ("native-service-status", service, "status", "status", "service_not_ready"),
    ("native-service-run", service, "run", "service_run", "service_response_timeout"),
    ("native-service-evidence", archive, "review", "status", "archive_review_incomplete"),
    ("native-market-install", market, "install", "market_install", "market_service_staged"),
    ("native-market-status", market, "status", "status", "market_service_not_ready"),
    ("native-market-run", market, "run", "market_run", "native_market_snapshot_partial"),
    ("native-market-verify", market, "verify", "market_verify", "native_market_snapshot_observed"),
]


@pytest.mark.parametrize("command,module,method,shape,status", DISPATCH_CASES,
                         ids=[case[0] for case in DISPATCH_CASES])
def test_exact_native_dispatch(monkeypatch, capsys, folders, command, module, method, shape, status):
    common, data, state = folders
    args = [ "--common-dir", common ]
    positional = (common,)
    kwargs = {}
    answers = []
    if shape in ("prepare", "risk_prepare", "check_prepare", "market_install"):
        args += ["--mt5-data-dir", data]
        positional += (data,)
        if shape != "market_install":
            kwargs.update(server=SERVER, login=LOGIN)
            answers = [f" {SERVER} ", f" {LOGIN} "]
        if shape in ("prepare", "check_prepare"):
            kwargs["symbol"] = SYMBOL
            answers.append(f" {SYMBOL} ")
        if shape == "check_prepare":
            kwargs["side"] = "sell"
            answers.append(" SELL ")
    elif shape in ("verify", "market_verify"):
        args += ["--challenge", NONCE]
        positional += (NONCE,)
        if shape == "market_verify":
            args += ["--state-dir", state]
            kwargs["state_dir"] = state
    elif shape == "service_run":
        args += ["--symbol", SYMBOL, "--side", "sell"]
        kwargs.update(symbol=SYMBOL, side="sell")
    elif shape == "market_run":
        args += ["--symbol", SYMBOL, "--timeframe", "M30", "--state-dir", state]
        kwargs.update(symbol=SYMBOL, tf="M30", state_dir=state)
    prompts = iter(answers)
    monkeypatch.setattr("builtins.input", lambda _: next(prompts))
    result = {"status": status, "order_authority": False}
    seen = []
    def fake(*a, **k):
        seen.append((a, k))
        return result.copy()
    monkeypatch.setattr(module, method, fake)
    code, out, err = invoke(monkeypatch, capsys, command, *args)
    assert code == 0 and not err and seen == [(positional, kwargs)]
    assert list(prompts) == []
    expected = {"snapshots": [result], "order_authority": False} if shape == "market_run" else result
    assert json.loads(out) == expected


@pytest.mark.parametrize("terminal_status", [None, "market_service_not_ready", "market_snapshot_timeout"])
def test_market_all_is_sequential_and_stops_without_retry(monkeypatch, capsys, folders, terminal_status):
    common, _, state = folders
    calls = []
    def run(selected, *, symbol, tf, state_dir):
        assert selected == common and symbol == SYMBOL and state_dir == state
        calls.append(tf)
        if terminal_status and len(calls) == 2:
            return {"status": terminal_status, "challenge": NONCE, "order_authority": False}
        return {"status": "native_market_snapshot_partial", "timeframe": tf, "order_authority": False}
    monkeypatch.setattr(market, "run", run)
    code, out, _ = invoke(monkeypatch, capsys, "native-market-run", "--common-dir", common,
                          "--symbol", SYMBOL, "--timeframe", "all", "--state-dir", state)
    expected = list(market.PERIODS)[:2] if terminal_status else list(market.PERIODS)
    result = json.loads(out)
    assert code == 0 and calls == expected and len(result["snapshots"]) == len(expected)
    assert result["order_authority"] is False
    assert result["snapshots"][-1]["status"] == (terminal_status or "native_market_snapshot_partial")
    if terminal_status:
        assert result["snapshots"][-1]["challenge"] == NONCE


@pytest.mark.parametrize("command,module,method", [
    ("native-verify", probe, "verify"),
    ("native-service-status", service, "status"),
    ("native-market-verify", market, "verify"),
])
@pytest.mark.parametrize("error", [
    ValueError(CANARY), OSError(CANARY), RuntimeError(CANARY),
    OverflowError(CANARY), EOFError(CANARY), KeyboardInterrupt(),
    UnicodeDecodeError("ascii", b"\xff", 0, 1, CANARY),
], ids=["raw-value", "raw-os", "runtime", "overflow", "eof", "cancel", "encoding"])
def test_native_cli_failure_redacts_untrusted_exception(monkeypatch, capsys, folders, command, module, method, error):
    def fail(*args, **kwargs):
        raise error
    monkeypatch.setattr(module, method, fail)
    code, out, err = invoke(monkeypatch, capsys, command, "--common-dir", folders[0],
                            "--challenge", NONCE)
    assert code == 4 and CANARY not in out + err
    assert "no trade authority" in out.lower() and not err


@pytest.mark.parametrize("command,module,method", [
    ("native-verify", probe, "verify"),
    ("native-service-status", service, "status"),
    ("native-market-verify", market, "verify"),
])
def test_native_cli_rejects_nonfinite_diagnostic_json(monkeypatch, capsys, folders, command, module, method):
    monkeypatch.setattr(module, method, lambda *a, **k: {
        "status": "fixture", "value": float("nan"), "order_authority": False
    })
    code, out, err = invoke(monkeypatch, capsys, command, "--common-dir", folders[0], "--challenge", NONCE)
    assert code == 4 and "NaN" not in out and "no trade authority" in out.lower() and not err


def write(path, lines):
    path.write_bytes(("\r\n".join(lines) + "\r\n").encode("ascii"))


def scope(common, now):
    write(common / service.SCOPE, [service.VERSION, TOKEN, SERVER, LOGIN])
    write(common / service.HEARTBEAT, [TOKEN, str(now), "ready"])
    write(common / market.HEARTBEAT, [market.VERSION, TOKEN, str(now), "ready"])


@pytest.mark.parametrize("family", ["risk", "check", "market"])
def test_actual_corrupt_numeric_file_rejected_without_echo_or_consumption(monkeypatch, capsys, folders, family):
    common, _, _ = folders
    now = int(time.time())
    if family == "risk":
        req, reply, consumed = risk._names(common, NONCE)
        write(req, [risk.VERSION, NONCE, SERVER, LOGIN, str(now)])
        write(reply, [risk.VERSION, NONCE, SERVER, LOGIN, CANARY, "USD",
                      "1000", "1000", "0", "1000", "6416", "0", "0", "demo",
                      "0|0|0|0|0|0|0|0|0", "END"])
        command = "native-risk-verify"
    elif family == "check":
        req, reply, consumed = adaptive._names(common, NONCE)
        header = [adaptive.VERSION, NONCE, SERVER, LOGIN, SYMBOL, "buy"]
        write(req, header + [str(now)])
        write(reply, header + [str(now), "demo", "blocked_quote",
                               CANARY + "|0|0|0|0|-1|-1|-1|-1|-1",
                               "|".join(["0"] * 22), "END"])
        command = "native-check-verify"
    else:
        scope(common, now)
        req, reply, consumed = market._names(common, NONCE)
        header = [market.VERSION, NONCE, SERVER, LOGIN, SYMBOL, "H1"]
        write(req, header + [str(now)])
        write(reply, header + [CANARY, str(now), str(now + 7200), "demo",
                               "Q|unavailable|0|0|0|.01|.01|2|10|5",
                               "S|unavailable|160|0|0", "END"])
        command = "native-market-verify"
    before = {p.name: p.read_bytes() for p in common.iterdir()}
    code, out, err = invoke(monkeypatch, capsys, command, "--common-dir", common, "--challenge", NONCE)
    assert code == 4 and CANARY not in out + err
    assert "no trade authority" in out.lower() and not consumed.exists()
    assert {p.name: p.read_bytes() for p in common.iterdir()} == before


def test_actual_market_missing_path_is_not_echoed(monkeypatch, capsys, folders):
    common, _, _ = folders
    private = common / CANARY
    private.mkdir()
    code, out, err = invoke(monkeypatch, capsys, "native-market-verify",
                            "--common-dir", private, "--challenge", NONCE)
    assert code == 4 and CANARY not in out + err
    assert "local file" in out.lower() and "no trade authority" in out.lower()


def test_pending_market_keeps_exact_validated_late_reply_challenge(monkeypatch, capsys, folders):
    common, _, _ = folders
    now = int(time.time())
    scope(common, now)
    req, _, _ = market._names(common, NONCE)
    write(req, [market.VERSION, NONCE, SERVER, LOGIN, SYMBOL, "H1", str(now)])
    write(common / market.QUEUE, [market.VERSION, TOKEN, NONCE])
    before = {p.name: p.read_bytes() for p in common.iterdir()}
    code, out, err = invoke(monkeypatch, capsys, "native-market-run", "--common-dir", common,
                            "--symbol", SYMBOL, "--timeframe", "H1")
    assert code == 4 and "native-market-verify --challenge " + NONCE in out
    assert "no trade authority" in out.lower() and not err
    assert {p.name: p.read_bytes() for p in common.iterdir()} == before


@pytest.mark.parametrize("command,message", [
    ("native-verify", "invalid challenge"),
    ("native-risk-verify", "invalid challenge"),
    ("native-check-verify", "invalid challenge"),
    ("native-market-verify", "invalid market challenge"),
])
def test_controlled_invalid_challenge_guidance(monkeypatch, capsys, folders, command, message):
    code, out, err = invoke(monkeypatch, capsys, command, "--common-dir", folders[0], "--challenge", CANARY)
    assert code == 4 and message in out and CANARY not in out + err and not err


@pytest.mark.parametrize("command", [
    "native-prepare", "native-risk-prepare", "native-check-prepare",
    "native-service-install", "native-market-install",
])
def test_prepare_install_requires_explicit_data_folder(monkeypatch, capsys, folders, command):
    monkeypatch.setattr("builtins.input", lambda _: pytest.fail("unexpected prompt before folder validation"))
    code, out, err = invoke(monkeypatch, capsys, command, "--common-dir", folders[0])
    assert code == 2 and "requires --mt5-data-dir" in err and not out

@pytest.mark.parametrize("command", ["native-service-run", "native-market-run"])
def test_actual_not_ready_run_reports_observation_without_creating_request(monkeypatch, capsys, folders, command):
    common, _, _ = folders
    write(common / service.SCOPE, [service.VERSION, TOKEN, SERVER, LOGIN])
    before = {p.name: p.read_bytes() for p in common.iterdir()}
    code, out, err = invoke(monkeypatch, capsys, command, "--common-dir", common,
                            "--symbol", SYMBOL, "--timeframe", "all")
    assert code == 0 and not err
    result = json.loads(out)
    if command == "native-market-run":
        assert result["snapshots"] == [{"status": "market_service_not_ready", "order_authority": False}]
    else:
        assert result["status"] == "service_not_ready" and result["order_submitted"] is False
    assert result["order_authority"] is False
    assert {p.name: p.read_bytes() for p in common.iterdir()} == before


@pytest.mark.parametrize("family", ["check", "market"])
def test_actual_valid_local_receipt_cli_consumes_once_without_authority(monkeypatch, capsys, folders, family):
    common, _, _ = folders
    now = int(time.time())
    if family == "check":
        req, reply, consumed = adaptive._names(common, NONCE)
        header = [adaptive.VERSION, NONCE, SERVER, LOGIN, SYMBOL, "buy"]
        write(req, header + [str(now)])
        write(reply, header + [str(now), "demo", "blocked_quote",
                               "0|0|0|0|0|-1|-1|-1|-1|-1",
                               "|".join(["0"] * 22), "END"])
        command, status = "native-check-verify", "blocked_quote"
    else:
        scope(common, now)
        req, reply, consumed = market._names(common, NONCE)
        header = [market.VERSION, NONCE, SERVER, LOGIN, SYMBOL, "H1"]
        write(req, header + [str(now)])
        write(reply, header + [str(now), str(now), str(now + 7200), "demo",
                               "Q|unavailable|0|0|0|.01|.01|2|10|5",
                               "S|unavailable|160|0|0", "END"])
        command, status = "native-market-verify", "native_market_snapshot_partial"
    code, out, err = invoke(monkeypatch, capsys, command, "--common-dir", common, "--challenge", NONCE)
    assert code == 0 and not err
    receipt = json.loads(out)
    assert receipt["status"] == status and receipt["order_authority"] is False
    assert receipt["order_submitted"] is False and receipt["execution_authorized"] is False
    assert json.loads(consumed.read_text())["order_authority"] is False
    before = consumed.read_bytes()
    code, out, err = invoke(monkeypatch, capsys, command, "--common-dir", common, "--challenge", NONCE)
    assert code == 4 and "consumed" in out and "no trade authority" in out.lower() and not err
    assert consumed.read_bytes() == before


def test_native_prepare_input_eof_never_writes_artifacts(monkeypatch, capsys, folders):
    common, data, _ = folders
    def eof(prompt):
        raise EOFError(CANARY)
    monkeypatch.setattr("builtins.input", eof)
    code, out, err = invoke(monkeypatch, capsys, "native-prepare", "--common-dir", common,
                            "--mt5-data-dir", data)
    assert code == 4 and CANARY not in out + err and "no trade authority" in out.lower()
    assert not list(common.iterdir()) and not list((data / "MQL5" / "Scripts").iterdir())
