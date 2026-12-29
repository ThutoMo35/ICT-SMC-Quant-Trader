"""Strict account performance contract, including real HTTP JSON."""
from http.server import ThreadingHTTPServer
from threading import Thread
from types import SimpleNamespace
from urllib.parse import urlencode
from urllib.request import urlopen
from urllib.error import HTTPError
import json
import pytest

from ict_smc_quant.broker_manager import make_handler
from ict_smc_quant.risk_metrics import ClosedTrade, performance_metrics
from ict_smc_quant.telemetry import TelemetryStore, stable_account_id


@pytest.fixture
def account(tmp_path):
    store = TelemetryStore(tmp_path / "metrics.sqlite3")
    identity = dict(terminal="MT5", server="demo", login="123", currency="USD")
    store.record_account_snapshot(identity, {})
    ident = stable_account_id("MT5", "demo", "123")
    def add(pnl, ticket="1", **extra):
        store.record_closed_trade(dict(identity, broker_company="Example",
            ticket=ticket, instrument="EURUSD", closed_at_utc="2026-12-25T00:00:00+00:00",
            gross_pnl=pnl, costs_complete=False, **extra))
    return store, ident, add


@pytest.fixture
def request_metrics(account):
    store, ident, _ = account
    server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(SimpleNamespace(telemetry=store)))
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    def request(equity="1000", account_id=ident, **extra):
        url = f"http://127.0.0.1:{server.server_port}/api/telemetry/performance?" + urlencode(
            dict(account_id=account_id, starting_equity=equity, **extra))
        try:
            response = urlopen(url, timeout=5)
        except HTTPError as exc:
            response = exc
        with response:
            def reject(token):
                raise ValueError(f"Nonstandard JSON token: {token}")
            return response.status, json.loads(response.read(), parse_constant=reject)
    try:
        yield request
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


@pytest.mark.parametrize("equity", ["NaN", "Infinity", "-Infinity", "0", "-1", "1e999", "abc", ""])
def test_bad_equity_http(request_metrics, equity):
    status, _ = request_metrics(equity)
    assert status == 400


@pytest.mark.parametrize("equity", [float("nan"), float("inf"), -float("inf"), 0, -1, True, "1000", None])
def test_invalid_equity_at_calculation_and_store(account, equity):
    store, ident, _ = account
    with pytest.raises(ValueError):
        performance_metrics([ClosedTrade(1)], equity)
    with pytest.raises(ValueError):
        store.performance_for_account(ident, equity)


@pytest.mark.parametrize("pnls,state,factor", [
    ([10, 20], "NO_LOSSES", None), ([0, 0], "NO_WINS_OR_LOSSES", None),
    ([-10], "FINITE", 0.0), ([10, -5], "FINITE", 2.0), ([], "NO_TRADES", None),
])
def test_profit_factor_semantics(account, request_metrics, pnls, state, factor):
    _, _, add = account
    for i, pnl in enumerate(pnls):
        add(pnl, str(i))
    status, result = request_metrics()
    assert status == 200
    perf = result["performance"]
    assert perf["profit_factor"] == factor
    assert perf["profit_factor_status"] == state
    assert perf["trade_count"] == len(pnls)
    assert result["net_pnl_status"] == ("PARTIAL_COSTS_NOT_FINAL" if pnls else "NO_TRADE_DATA")
    assert result["currency"] == "USD"
    if not pnls:
        assert perf["win_rate"] is None and perf["expectancy"] is None


def test_unknown_account_is_not_zero_metrics(request_metrics):
    status, body = request_metrics(account_id="acct-unknown")
    assert status == 404 and "performance" not in body


def test_known_account_unmatched_strategy_is_empty(request_metrics, account):
    account[2](12)
    status, result = request_metrics(strategy_id="missing")
    assert status == 200
    assert result["performance"]["trade_count"] == 0
    assert result["performance"]["profit_factor_status"] == "NO_TRADES"


@pytest.mark.parametrize("trade", [ClosedTrade(float("nan")), ClosedTrade(1, slippage=float("inf")),
                                    ClosedTrade(1e308, commission=-1e308)])
def test_nonfinite_trade_components_fail(trade):
    with pytest.raises(ValueError):
        performance_metrics([trade], 1000)


def test_aggregate_overflow_is_not_published():
    with pytest.raises(ValueError):
        performance_metrics([ClosedTrade(1e308), ClosedTrade(1e308)], 1000)


def test_reject_invalid_spread_before_persisting(account):
    store, _, add = account
    with pytest.raises(ValueError, match="spread/slippage"):
        add(10, spread_cost=float("nan"))
    assert store.summary()["closed_trades"] == 0


def test_nonfinite_api_response_fails_closed(account, request_metrics, monkeypatch):
    monkeypatch.setattr(account[0], "performance_for_account", lambda *args: {"bad": float("nan")})
    status, result = request_metrics()
    assert status == 503 and "error" in result


def test_supplied_baseline_is_not_verified(account, request_metrics):
    account[2](10)
    status, result = request_metrics("2500")
    assert status == 200
    assert result["starting_equity"] == 2500
    assert result["starting_equity_source"] == "CALLER_SUPPLIED_UNVERIFIED"
