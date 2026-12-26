from datetime import datetime, timezone
from ict_smc_quant.telemetry import TelemetryStore, stable_account_id


def test_account_snapshots_are_persisted_and_idempotent(tmp_path):
    store = TelemetryStore(tmp_path / "telemetry.sqlite3")
    snap = {
        "terminal": "MT5", "server": "Demo-Server", "login": "123456",
        "broker_company": "Example Broker", "currency": "USD", "is_demo": True,
        "balance": 1000.0, "equity": 1010.0, "free_margin": 900.0,
        "leverage": 100, "observed_at_utc": "2026-12-25T00:00:00+00:00",
    }
    latency = {"state": "healthy", "terminal_ping_ms": 35.0,
               "bridge_rtt_ms": None, "jitter_ms": 2.0, "heartbeat_age_ms": 1.0}
    assert store.record_account_snapshot(snap, latency) is True
    assert store.record_account_snapshot(snap, latency) is False
    summary = store.summary()
    assert summary["account_count"] == 1
    assert summary["account_snapshots"] == 1
    assert summary["data_status"] == "OBSERVED_DATA"
    assert store.latest_account_id() == stable_account_id("MT5", "Demo-Server", "123456")


def test_closed_trade_pnl_uses_signed_broker_cost_components(tmp_path):
    store = TelemetryStore(tmp_path / "telemetry.sqlite3")
    trade = {
        "terminal": "MT5", "server": "Demo-Server", "login": "123456",
        "broker_company": "Example Broker", "currency": "USD", "ticket": "9001",
        "instrument": "EURUSD", "direction": "long",
        "closed_at_utc": "2026-12-25T01:00:00+00:00", "volume": 0.1,
        "gross_pnl": 12.0, "commission": -1.0, "swap": -0.5,
        "costs_complete": False, "strategy_id": "unattributed",
    }
    assert store.record_closed_trade(trade) is True
    assert store.record_closed_trade(trade) is False
    rows = store.closed_trades()
    assert len(rows) == 1
    assert rows[0].pnl_net == 10.5
    summary = store.summary()
    assert summary["closed_trades"] == 1
    assert summary["unattributed_trades"] == 1
    assert summary["trades_with_incomplete_costs"] == 1
    assert summary["net_pnl_status"] == "PARTIAL_COSTS_NOT_FINAL"


def test_operational_events_are_append_only_and_deduplicated(tmp_path):
    store = TelemetryStore(tmp_path / "telemetry.sqlite3")
    args = dict(source="MT5", component="broker_connection",
                event_type="heartbeat", severity="warning",
                detail="latency elevated", event_key="event-001")
    assert store.record_operational_event(**args)
    assert not store.record_operational_event(**args)
    assert store.summary()["operational_events"] == 1


def test_invalid_closed_trade_is_rejected(tmp_path):
    store = TelemetryStore(tmp_path / "telemetry.sqlite3")
    try:
        store.record_closed_trade({"ticket": "1"})
    except ValueError as exc:
        assert "missing required fields" in str(exc)
    else:
        raise AssertionError("incomplete trade record must be rejected")



def test_performance_metrics_are_scoped_to_one_account_and_currency(tmp_path):
    store = TelemetryStore(tmp_path / "telemetry.sqlite3")
    base = {
        "terminal": "MT5", "server": "Demo-Server", "login": "123456",
        "broker_company": "Example Broker", "currency": "USD",
        "instrument": "EURUSD", "direction": "long", "volume": 0.1,
        "gross_pnl": 12.0, "commission": -1.0, "swap": -0.5,
        "costs_complete": False, "strategy_id": "baseline-v1",
    }
    for ticket, close_time in [("101", "2026-12-25T01:00:00+00:00"),
                               ("102", "2026-12-25T02:00:00+00:00")]:
        trade = dict(base, ticket=ticket, closed_at_utc=close_time)
        store.record_closed_trade(trade)
    account_id = stable_account_id("MT5", "Demo-Server", "123456")
    result = store.performance_for_account(account_id, 1000, "baseline-v1")
    assert result["currency"] == "USD"
    assert result["performance"]["trade_count"] == 2
    assert result["net_pnl_status"] == "PARTIAL_COSTS_NOT_FINAL"


def test_performance_refuses_mixed_currencies_for_same_account(tmp_path):
    store = TelemetryStore(tmp_path / "telemetry.sqlite3")
    base = {
        "terminal": "MT5", "server": "Demo-Server", "login": "123456",
        "broker_company": "Example Broker", "instrument": "EURUSD",
        "direction": "long", "volume": 0.1, "gross_pnl": 1.0,
        "costs_complete": True, "strategy_id": "baseline-v1",
    }
    for ticket, currency in [("201", "USD"), ("202", "EUR")]:
        store.record_closed_trade(dict(base, ticket=ticket, currency=currency,
            closed_at_utc="2026-12-25T03:00:00+00:00"))
    account_id = stable_account_id("MT5", "Demo-Server", "123456")
    try:
        store.performance_for_account(account_id, 1000)
    except ValueError as exc:
        assert "multiple currencies" in str(exc)
    else:
        raise AssertionError("mixed-currency aggregation must be rejected")
