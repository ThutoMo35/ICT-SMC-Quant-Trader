from datetime import datetime, timedelta, timezone
from types import SimpleNamespace as NS
from concurrent.futures import ThreadPoolExecutor

import pytest
from ict_smc_quant.demo_ledger import DemoLedger, capture_demo_exposure
from ict_smc_quant.broker_connection import BrokerConnectionConfig, TerminalKind
from ict_smc_quant.demo_readiness import readiness

NOW = datetime(2026,12,28,16,0,tzinfo=timezone.utc)
CFG = BrokerConnectionConfig(TerminalKind.MT5,"Demo","Demo-Server","123","opaque-secret-ref",account_label="demo")


class FakeTerminal:
    ACCOUNT_TRADE_MODE_DEMO = 0
    def __init__(self):
        self.account = NS(login=123, server="Demo-Server", trade_mode=0,
                          currency="USD", balance=1000., equity=995., margin_free=900.)
        self.positions = (NS(ticket=10, symbol="EURUSD.a", type=0, volume=.01, price_open=1.2, sl=1.19, tp=1.22),)
        self.orders = ()
        self.deals = (NS(ticket=111, order=12, position_id=10, symbol="EURUSD.a", entry=1, type=1,
                         time_msc=int(NOW.timestamp()*1000)-1000, volume=.01, price=1.19,
                         profit=-10., commission=-.1, swap=0., fee=0.),)
        self.calls = []
    def account_info(self):
        return self.account
    def terminal_info(self):
        return NS(connected=True)
    def positions_get(self):
        return self.positions
    def orders_get(self):
        return self.orders
    def history_deals_get(self, start, end):
        self.calls.append((start,end))
        if self.deals is None:return None
        return tuple(d for d in self.deals if int(start.timestamp()*1000)<=d.time_msc<=int(end.timestamp()*1000))
    def order_send(self,*a,**k):
        raise AssertionError("broker dispatch must never be called")


def receipt(api=None, now=NOW):
    return capture_demo_exposure(api or FakeTerminal(), CFG, clock=lambda:now)


def test_persistent_observation_idempotence_and_staleness(tmp_path):
    path=tmp_path/"telemetry.sqlite3"
    d=DemoLedger(path)
    r=receipt()
    x=d.record(r)
    assert x==d.record(r)
    s=DemoLedger(path).status(r["account_id"],now=NOW+timedelta(seconds=5))
    assert s["fresh"] and s["positions"]==1 and s["orders"]==0 and s["deals_24h"]==1
    assert s["receipt_id"]==x and not s["broker_risk_ledger_reconciled"]
    assert not DemoLedger(path).status(r["account_id"],now=NOW+timedelta(seconds=31))["fresh"]
    assert not d.status(r["account_id"],now=NOW-timedelta(seconds=1))["fresh"]
    assert not d.status("acct-other",now=NOW)["fresh"]
    conflicting=dict(r,equity=990.)
    with pytest.raises(ValueError, match="conflicting"):
        d.record(conflicting)
    d.record_failure(r["account_id"],now=NOW+timedelta(seconds=6))
    assert not DemoLedger(path).status(r["account_id"],now=NOW+timedelta(seconds=7))["fresh"]
    assert d.status(r["account_id"],now=NOW+timedelta(seconds=7))["status"]=="observation_failed"
    assert d.record(receipt(now=NOW+timedelta(seconds=8)))!=x
    assert d.status(r["account_id"],now=NOW+timedelta(seconds=9))["fresh"]


@pytest.mark.parametrize("mode", [1,2,None,False])
def test_live_contest_and_ambiguous_mode_rejected(mode):
    api=FakeTerminal();api.account.trade_mode=mode
    with pytest.raises(PermissionError):
        receipt(api)


def test_explicit_demo_label_required():
    cfg=BrokerConnectionConfig(TerminalKind.MT5,"Demo","Demo-Server","123","ref")
    with pytest.raises(PermissionError):
        capture_demo_exposure(FakeTerminal(),cfg,clock=lambda:NOW)


def test_interleaved_account_switch_rejected():
    api=FakeTerminal()
    def switch():
        api.account.login=456
        return ()
    api.orders_get=switch
    with pytest.raises(PermissionError):
        receipt(api)


@pytest.mark.parametrize("name", ["positions","orders","deals"])
def test_unavailable_broker_collection_never_means_empty(name):
    api=FakeTerminal();setattr(api,name,None)
    with pytest.raises(ValueError,match="unavailable"):
        receipt(api)


def test_duplicate_tickets_and_nonfinite_values_rejected():
    api=FakeTerminal()
    api.positions=api.positions*2
    with pytest.raises(ValueError,match="duplicate"):
        receipt(api)
    api=FakeTerminal();api.positions[0].sl=float("nan")
    with pytest.raises(ValueError,match="numeric"):
        receipt(api)


def test_torn_inventory_rejected():
    api=FakeTerminal()
    calls=[0]
    def positions():
        calls[0]+=1
        return api.positions if calls[0]==1 else ()
    api.positions_get=positions
    with pytest.raises(ValueError,match="exposure changed"):
        receipt(api)


def test_fresh_inventory_is_not_risk_authority(tmp_path):
    ledger=DemoLedger(tmp_path/"db")
    r=receipt();ledger.record(r)
    result=readiness(snapshot={"broker_detection":{"account_mode":"demo",
        "terminal_reported_trade_allowed":True,"terminal_reported_ea_allowed":True,
        "terminal_reported_connected":True}},latency={"state":"healthy"},
        credential_selected=True,persistent_diagnostics=True,reconciliation=ledger.status(r["account_id"],now=NOW))
    assert result["checks"]["fresh_read_only_broker_inventory"]
    assert not result["checks"]["broker_risk_ledger_reconciled"]
    assert not result["demo_order_routing_enabled"]


def append(ledger, state, seq, evidence=None, intent="intent-1", event_id=None):
    return ledger.fixture_event("fixture-account",intent,event_id or f"{intent}-{seq}",state,expected_seq=seq,
                                observed_at=NOW+timedelta(seconds=seq),evidence=evidence or {})


def test_fixture_lifecycle_restart_and_partial_fill(tmp_path):
    path=tmp_path/"db";ledger=DemoLedger(path)
    for seq,state in enumerate(("prepared","checking","check_passed","submission_started","broker_accepted")):
        append(ledger,state,seq,{"requested_volume":.03} if seq==0 else {})
    ledger=DemoLedger(path)
    assert ledger.fixture_state("fixture-account","intent-1")["state"]=="broker_accepted"
    first=append(ledger,"partially_filled",5,{"deal_ticket":"101","volume":.01})
    assert append(ledger,"partially_filled",5,{"deal_ticket":"101","volume":.01})==first
    with pytest.raises(ValueError,match="deal already"):
        append(ledger,"partially_filled",6,{"deal_ticket":"101","volume":.01})
    with pytest.raises(ValueError,match="volume inconsistent"):
        append(ledger,"filled",6,{"deal_ticket":"102","volume":.01})
    append(ledger,"filled",6,{"deal_ticket":"102","volume":.02})
    append(ledger,"partially_closed",7,{"deal_ticket":"103","volume":.01})
    append(ledger,"closed",8,{"deal_ticket":"104","volume":.02})
    assert ledger.fixture_state("fixture-account","intent-1")["state"]=="closed"
    with pytest.raises(ValueError,match="illegal"):
        append(ledger,"submission_started",9)


def _accepted(ledger, intent):
    for seq, state in enumerate(("prepared", "checking", "check_passed", "submission_started", "broker_accepted")):
        append(ledger, state, seq, {"requested_volume": 2} if seq == 0 else {}, intent=intent)


@pytest.mark.parametrize("state", ["partially_filled", "filled", "partially_closed", "closed"])
def test_deal_ticket_belongs_to_one_event_across_intents(tmp_path, state):
    path = tmp_path/"db"
    ledger = DemoLedger(path)
    _accepted(ledger, "a")
    _accepted(ledger, "b")
    ticket = 18446744073709551615
    first = append(ledger, "filled", 5, {"deal_ticket": ticket, "volume": 2}, intent="a")
    ledger = DemoLedger(path)
    assert append(ledger, "filled", 5, {"deal_ticket": ticket, "volume": 2}, intent="a") == first
    closing = state in ("partially_closed", "closed")
    if closing:
        append(ledger, "filled", 5, {"deal_ticket": str(ticket - 1), "volume": 2}, intent="b")
    before = ledger.fixture_state("fixture-account", "b")
    with pytest.raises(ValueError, match="deal already recorded"):
        append(ledger, state, 6 if closing else 5,
               {"deal_ticket": "00" + str(ticket), "volume": 1 if state.startswith("partially") else 2},
               intent="b")
    assert ledger.fixture_state("fixture-account", "b") == before


@pytest.mark.parametrize("ticket", [0, "000", "²", "１２"])
def test_fixture_deal_requires_positive_ascii_ticket(tmp_path, ticket):
    ledger = DemoLedger(tmp_path/"db")
    _accepted(ledger, "a")
    with pytest.raises(ValueError, match="ticket"):
        append(ledger, "filled", 5, {"deal_ticket": ticket, "volume": 2}, intent="a")
    assert ledger.fixture_state("fixture-account", "a")["state"] == "broker_accepted"


def test_concurrent_deal_reuse_has_one_winner_across_intents(tmp_path):
    path = tmp_path/"db"
    ledger = DemoLedger(path)
    intents = [f"order-{n}" for n in range(6)]
    for intent in intents:
        _accepted(ledger, intent)

    def claim(intent):
        try:
            append(DemoLedger(path), "filled", 5, {"deal_ticket": "4401", "volume": 2}, intent=intent)
            return True
        except ValueError as exc:
            assert "deal already recorded" in str(exc)
            return False

    with ThreadPoolExecutor(max_workers=6) as pool:
        assert sum(pool.map(claim, intents)) == 1
    states = [ledger.fixture_state("fixture-account", key)["state"] for key in intents]
    assert states.count("filled") == 1 and states.count("broker_accepted") == 5


def test_uncertain_submission_cannot_be_blindly_retried(tmp_path):
    path=tmp_path/"db";d=DemoLedger(path)
    for i,s in enumerate(("prepared","checking","check_passed","submission_started","submission_unknown")):
        append(d,s,i,{"requested_volume":.01} if i==0 else {})
    d=DemoLedger(path)
    with pytest.raises(ValueError,match="illegal"):
        append(d,"submission_started",5)
    with pytest.raises(ValueError,match="reconciliation"):
        append(d,"broker_accepted",5)
    append(d,"broker_accepted",5,{"reconciled_receipt":"fixture-broker-observed-1"})
    assert d.fixture_state("fixture-account","intent-1")["state"]=="broker_accepted"


def test_concurrent_lifecycle_same_revision_only_one_transition(tmp_path):
    d=DemoLedger(tmp_path/"db")
    append(d,"prepared",0,{"requested_volume":.01})
    def worker(n):
        try:
            append(d,"checking",1,event_id=f"worker-{n}")
            return True
        except ValueError:
            return False
    with ThreadPoolExecutor(max_workers=8) as pool:
        assert sum(pool.map(worker,range(8)))==1
    assert d.fixture_state("fixture-account","intent-1")["seq"]==2


def test_fixture_lifecycle_cannot_use_real_account_key(tmp_path):
    d=DemoLedger(tmp_path/"db")
    with pytest.raises(PermissionError):
        d.fixture_event("acct-real", "x","y","prepared",expected_seq=0,observed_at=NOW,evidence={"requested_volume":1})


def test_real_local_manager_reconcile_read_only_route(tmp_path):
    from ict_smc_quant.broker_manager import BrokerManagerState
    from ict_smc_quant.telemetry import TelemetryStore
    s=BrokerManagerState(TelemetryStore(tmp_path/"telemetry.sqlite3"))
    with pytest.raises(ValueError):
        s.reconcile_demo()
    s.mt5_config=CFG
    s.mt5_adapter._connected=True
    s.mt5_adapter._mt5=FakeTerminal()
    result=s.reconcile_demo()
    assert result["fresh"] and result["positions"]==1
    assert not result["broker_risk_ledger_reconciled"]
    s.mt5_adapter._mt5.account.trade_mode=2
    # Fake terminal supplies safe shutdown so mode changes can disconnect.
    s.mt5_adapter._mt5.shutdown=lambda:None
    with pytest.raises(ValueError):
        s.reconcile_demo()
    assert not s.mt5_adapter._connected
    s.tasks.close()

def test_reconciliation_http_is_local_same_origin_and_has_no_order_route(tmp_path):
    import json
    import http.client
    from threading import Thread
    from http.server import ThreadingHTTPServer
    from ict_smc_quant.broker_manager import BrokerManagerState, make_handler
    from ict_smc_quant.telemetry import TelemetryStore

    s=BrokerManagerState(TelemetryStore(tmp_path/"telemetry.sqlite3"))
    server=ThreadingHTTPServer(("127.0.0.1",0),make_handler(s))
    thread=Thread(target=server.serve_forever,daemon=True);thread.start()
    origin=f"http://127.0.0.1:{server.server_port}"
    def request(path, payload, req_origin=None):
        conn=http.client.HTTPConnection("127.0.0.1",server.server_port,timeout=5)
        try:
            headers={"Content-Type":"application/json"}
            if req_origin:headers["Origin"]=req_origin
            conn.request("POST",path,json.dumps(payload),headers)
            r=conn.getresponse()
            return r.status,json.loads(r.read())
        finally:
            conn.close()
    try:
        assert request("/api/mt5/reconcile",{})[0]==403
        assert request("/api/mt5/reconcile",{},origin+".evil")[0]==403
        assert request("/api/mt5/reconcile",{"account":"foreign"},origin)[0]==400
        assert request("/api/mt5/reconcile",{},origin)[0]==400
        s.mt5_config=CFG;s.mt5_adapter._connected=True;s.mt5_adapter._mt5=FakeTerminal()
        code,data=request("/api/mt5/reconcile",{},origin)
        assert code==200 and data["reconciliation"]["positions"]==1
        assert not data["reconciliation"]["broker_risk_ledger_reconciled"]
        assert request("/api/mt5/order",{},origin)[0]==404
    finally:
        server.shutdown();thread.join();server.server_close();s.tasks.close()

def test_reconnect_invalidates_receipt_even_if_age_is_fresh(tmp_path):
    d=DemoLedger(tmp_path/"db")
    r=receipt();d.record(r)
    d.record_failure(r["account_id"],now=NOW+timedelta(seconds=1),reason="session_changed")
    s=d.status(r["account_id"],now=NOW+timedelta(seconds=2))
    assert not s["fresh"] and s["status"]=="not_observed_this_session"
    d.record(receipt(now=NOW+timedelta(seconds=3)))
    assert d.status(r["account_id"],now=NOW+timedelta(seconds=4))["fresh"]

def test_balance_change_during_capture_is_rejected_even_with_mutable_fixture():
    api=FakeTerminal()
    def mutate():
        api.account.balance=999.
        return ()
    api.orders_get=mutate
    with pytest.raises(ValueError,match="balance changed"):
        receipt(api)


def test_read_transaction_is_query_only_and_pins_committed_snapshot(tmp_path):
    import sqlite3
    from ict_smc_quant.telemetry import TelemetryStore

    store = TelemetryStore(tmp_path / "telemetry.sqlite3")
    ledger = DemoLedger(store.path)
    r = receipt()
    ledger.record(r)
    with ledger._transaction(read_only=True) as reader:
        assert reader.execute("PRAGMA query_only").fetchone()[0] == 1
        sql = "SELECT COUNT(*) FROM demo_exposure_failures"
        assert reader.execute(sql).fetchone()[0] == 0
        # WAL permits a separate writer to commit during this projection,
        # but the projection must not combine rows across commits.
        ledger.record_failure(r["account_id"], now=NOW+timedelta(seconds=1))
        assert reader.execute(sql).fetchone()[0] == 0
        with pytest.raises(sqlite3.OperationalError, match="readonly"):
            reader.execute("DELETE FROM demo_exposure_receipts")
    assert ledger.status(r["account_id"], now=NOW+timedelta(seconds=2))["status"] == "observation_failed"
    with ledger._transaction() as writer:
        assert writer.execute("PRAGMA query_only").fetchone()[0] == 0
        assert writer.execute("SELECT COUNT(*) FROM demo_exposure_receipts").fetchone()[0] == 1
