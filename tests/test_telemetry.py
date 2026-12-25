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
    summary = store.summary(starting_equity=1000)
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
