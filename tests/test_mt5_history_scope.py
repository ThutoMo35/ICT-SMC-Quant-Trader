"""Read-only history ingestion must never cross demo-account scopes."""
from types import SimpleNamespace as NS
import time

import pytest

from ict_smc_quant.broker_connection import BrokerConnectionConfig, TerminalKind
from ict_smc_quant.broker_manager import BrokerManagerState
from ict_smc_quant.telemetry import TelemetryStore, stable_account_id


class HistoryAPI:
    ACCOUNT_TRADE_MODE_DEMO = 0
    DEAL_ENTRY_OUT = 1
    DEAL_TYPE_BUY = 0

    def __init__(self):
        self.calls = 0
        self.on_read = None
        self.shutdowns = 0
        self.account = NS(login=100, server="Demo-A", currency="USD", trade_mode=0)
        self.deals = (NS(ticket=42, entry=1, time=int(time.time())-60,
                         type=0, position_id=7, symbol="EURUSD", volume=.1,
                         profit=12., commission=-1., swap=0., fee=0.),)

    def terminal_info(self):
        return NS(connected=True)

    def account_info(self):
        return self.account

    def history_deals_get(self, *_):
        self.calls += 1
        if self.on_read:
            self.on_read()
        return self.deals

    def shutdown(self):
        self.shutdowns += 1


def pair(state, api, login=100, server="Demo-A", currency="USD"):
    api.account = NS(login=login, server=server, currency=currency, trade_mode=0)
    state.mt5_config = BrokerConnectionConfig(TerminalKind.MT5, "Fixture broker",
          server, str(login), "test-ref", account_label="demo")
    state.mt5_snapshot = dict(terminal="MT5", server=server, login=str(login),
          currency=currency, broker_company="Fixture broker", is_demo=True)
    state.mt5_adapter._connected = True
    state.mt5_adapter._mt5 = api


@pytest.fixture
def manager(tmp_path, monkeypatch):
    monkeypatch.setenv("ICTSMC_TASK_HISTORY_DB", str(tmp_path / "tasks.sqlite3"))
    s = BrokerManagerState(TelemetryStore(tmp_path / "telemetry.sqlite3"))
    try:
        yield s
    finally:
        s.tasks.close()


def count(state, login, server):
    return len(state.telemetry.closed_trades(account_id=stable_account_id("MT5",server,str(login))))


def test_same_ticket_and_immediate_switch_across_three_scopes(manager):
    api = HistoryAPI()
    pair(manager, api)
    manager._sync_mt5_closed_deals(api)
    manager._sync_mt5_closed_deals(api)
    assert api.calls == 1
    pair(manager, api, login=200)
    manager._sync_mt5_closed_deals(api)
    pair(manager, api, login=100, server="Demo-B")
    manager._sync_mt5_closed_deals(api)
    assert api.calls == 3
    assert count(manager,100,"Demo-A")==count(manager,200,"Demo-A")==count(manager,100,"Demo-B")==1
    pair(manager,api)
    manager._sync_mt5_closed_deals(api)
    assert api.calls==3
    assert manager.telemetry.summary()["closed_trades"]==3
    assert manager.telemetry.summary()["unattributed_trades"]==3
    assert manager.telemetry.summary()["trades_with_incomplete_costs"]==3


@pytest.mark.parametrize("change", ["login","server","currency","mode"])
def test_changed_scope_during_history_read_discards_entire_batch(manager,change):
    api=HistoryAPI()
    pair(manager,api)
    def mutate():
        if change=="login":api.account.login=200
        elif change=="server":api.account.server="Demo-B"
        elif change=="currency":api.account.currency="EUR"
        else:api.account.trade_mode=2
    api.on_read=mutate
    manager._sync_mt5_closed_deals(api)
    assert api.calls==1
    assert manager.telemetry.summary()["closed_trades"]==0
    assert manager.mt5_snapshot is None
    assert api.shutdowns==1


def test_wrong_snapshot_identity_rejected_before_history_request(manager):
    api=HistoryAPI()
    pair(manager,api)
    manager.mt5_snapshot["login"]="200"
    manager._sync_mt5_closed_deals(api)
    assert api.calls==0
    assert manager.telemetry.summary()["closed_trades"]==0


def test_restart_duplicate_ticket_is_persistently_idempotent(manager):
    api=HistoryAPI()
    pair(manager,api)
    manager._sync_mt5_closed_deals(api)
    reopened=BrokerManagerState(TelemetryStore(manager.telemetry.path))
    try:
        pair(reopened,api)
        reopened._sync_mt5_closed_deals(api)
        assert api.calls==2
        assert count(reopened,100,"Demo-A")==1
    finally:
        reopened.tasks.close()


@pytest.mark.parametrize("mode", [2,None])
def test_unverified_or_live_mode_rejected_before_read(manager,mode):
    api=HistoryAPI()
    pair(manager,api)
    api.account.trade_mode=mode
    manager._sync_mt5_closed_deals(api)
    assert api.calls==0
    assert manager.telemetry.summary()["closed_trades"]==0
    assert manager.mt5_snapshot is None


def test_scope_checked_even_when_history_read_raises(manager):
    api=HistoryAPI()
    pair(manager,api)
    def change_and_fail():
        api.account.login=200
        raise RuntimeError("broker read failed")
    api.on_read=change_and_fail
    manager._sync_mt5_closed_deals(api)
    assert api.calls==1
    assert manager.telemetry.summary()["closed_trades"]==0
    assert manager.mt5_snapshot is None
    assert api.shutdowns==1


def test_currency_change_before_refresh_cannot_contaminate_snapshot(manager):
    api=HistoryAPI()
    pair(manager,api)
    api.account.currency="EUR"
    api.account.balance=5000.
    api.account.equity=5010.
    api.account.margin_free=5000.
    manager.refresh_mt5()
    assert manager.telemetry.summary()["account_snapshots"]==0
    assert manager.telemetry.summary()["closed_trades"]==0
    assert manager.mt5_snapshot is None
    assert api.calls==0
