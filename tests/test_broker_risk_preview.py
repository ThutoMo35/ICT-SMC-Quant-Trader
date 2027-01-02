from datetime import datetime,timezone,timedelta
from types import SimpleNamespace as NS
import pytest
from ict_smc_quant.broker_connection import BrokerConnectionConfig,TerminalKind
from ict_smc_quant.broker_risk_preview import preview

NOW=datetime(2026,12,28,17,0,tzinfo=timezone.utc)
CFG=BrokerConnectionConfig(TerminalKind.MT5,"Demo","Demo-Server","123","opaque",account_label="demo")


class FakeAPI:
    ACCOUNT_TRADE_MODE_DEMO=0
    ORDER_TYPE_BUY=0
    ORDER_TYPE_SELL=1
    SYMBOL_TRADE_MODE_FULL=4
    SYMBOL_TRADE_MODE_LONGONLY=1
    SYMBOL_TRADE_MODE_SHORTONLY=2
    SYMBOL_CALC_MODE_FOREX=0
    def __init__(self):
        self.account=NS(login=123,server="Demo-Server",trade_mode=0,currency="USD",balance=10000.,equity=10000.,margin_free=9980.)
        self.info=NS(name="EURUSD.a",trade_mode=4,volume_min=.01,volume_max=10.,volume_step=.01,
                     trade_tick_size=.00001,point=.00001,trade_stops_level=10,trade_calc_mode=0,
                     trade_contract_size=100000,currency_profit="USD")
        self.tick=NS(time_msc=int(NOW.timestamp()*1000),bid=1.20000,ask=1.20010)
        self.calls=[]
    def terminal_info(self):return NS(connected=True)
    def account_info(self):return self.account
    def symbol_info(self,symbol):return self.info
    def symbol_info_tick(self,symbol):return self.tick
    def order_calc_profit(self,action,symbol,volume,entry,exit):
        self.calls.append(("calc",action,symbol,volume,entry,exit))
        return (exit-entry)*(1 if action==0 else -1)*volume*100000
    def order_calc_margin(self,action,symbol,volume,entry):
        self.calls.append(("margin",action,symbol,volume,entry))
        return volume*1000
    def order_check(self,*a,**kw):raise AssertionError("valuation is not an order check")
    def order_send(self,*a,**kw):raise AssertionError("valuation cannot send")


def calc(api=None,**kwargs):
    inputs=dict(symbol="EURUSD.a",side="buy",volume=.01,stop=1.199,target=1.203,clock=lambda:NOW)
    inputs.update(kwargs)
    return preview(api or FakeAPI(),CFG,**inputs)


def test_exact_demo_contract_gross_valuation_and_no_authority():
    api=FakeAPI();r=calc(api)
    assert r["entry"]==1.20010 and r["gross_stop_loss"]==pytest.approx(1.1)
    assert r["gross_target_reward"]==pytest.approx(2.9)
    assert r["gross_notional_account"]==pytest.approx(1200.1)
    assert not r["execution_authorized"] and not r["broker_risk_authorized"]
    assert not r["costs_included"] and len(api.calls)==3


def test_sell_uses_executable_bid_and_proper_protection():
    r=calc(side="sell",stop=1.201,target=1.198)
    assert r["entry"]==1.2 and r["gross_stop_loss"]==pytest.approx(1.)
    assert r["gross_target_reward"]==pytest.approx(2.)


@pytest.mark.parametrize("mode",[1,2,False,None])
def test_demo_identity_mode_rejected_before_any_valuation(mode):
    api=FakeAPI();api.account.trade_mode=mode
    with pytest.raises(PermissionError):calc(api)
    assert not api.calls


@pytest.mark.parametrize("params", [{"volume":.015},{"volume":.001},{"stop":1.2002},{"target":1.199},{"stop":1.199001},{"stop":1.19999},{"symbol":"EURUSD"},{"volume":float("nan")},{"side":"long"}])
def test_nonconforming_input_rejected(params):
    api=FakeAPI()
    with pytest.raises(ValueError):calc(api,**params)
    assert not api.calls


def test_stale_quote_and_future_quote_rejected():
    for delta in (-6000,1000):
        api=FakeAPI();api.tick.time_msc+=delta
        with pytest.raises(ValueError,match="stale or future"):calc(api)
        assert not api.calls


def test_quote_change_during_valuation_rejected():
    api=FakeAPI()
    def changed(*args):
        api.tick.ask+=.00001
        return 10.
    api.order_calc_margin=changed
    with pytest.raises(ValueError,match="quote changed"):calc(api)


def test_none_and_unknown_currency_are_not_invented():
    api=FakeAPI();api.order_calc_profit=lambda *_:None
    with pytest.raises(ValueError):calc(api)
    api=FakeAPI();api.info.currency_profit="JPY"
    r=calc(api)
    assert r["gross_notional_account"] is None and "account_currency_notional_unverified" in r["blockers"]


def test_identity_switch_while_calculating_blocks():
    api=FakeAPI()
    def change(*args):
        api.account.login=456
        return -1.
    api.order_calc_profit=change
    with pytest.raises(PermissionError):calc(api)

def test_valuation_receipt_is_persistent_and_never_authorizes_without_inventory(tmp_path):
    from ict_smc_quant.demo_ledger import DemoLedger
    import sqlite3
    path=tmp_path/"ledger.db";d=DemoLedger(path)
    v=calc()
    recorded=d.record_valuation(v)
    assert not recorded["execution_authorized"]
    assert recorded["inventory_receipt_id"] is None and "fresh_inventory_receipt_missing" in recorded["blockers"]
    assert DemoLedger(path).record_valuation(v)==recorded
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT COUNT(*) FROM demo_valuation_receipts").fetchone()[0]==1


def test_broker_preview_http_requires_exact_origin_demo_and_no_dispatch(tmp_path):
    import http.client,json,time
    from ict_smc_quant.broker_manager import BrokerManagerState,make_handler
    from ict_smc_quant.telemetry import TelemetryStore
    from http.server import ThreadingHTTPServer
    from threading import Thread
    s=BrokerManagerState(TelemetryStore(tmp_path/"telemetry.db"))
    server=ThreadingHTTPServer(("127.0.0.1",0),make_handler(s))
    t=Thread(target=server.serve_forever,daemon=True);t.start();origin=f"http://127.0.0.1:{server.server_port}"
    payload={"symbol":"EURUSD.a","side":"buy","volume":.01,"stop":1.199,"target":1.203}
    def post(path,body,header=None):
        c=http.client.HTTPConnection("127.0.0.1",server.server_port,timeout=4)
        try:
            headers={"Content-Type":"application/json"}
            if header:headers["Origin"]=header
            c.request("POST",path,json.dumps(body),headers);r=c.getresponse()
            return r.status,json.loads(r.read())
        finally:c.close()
    try:
        assert post("/api/mt5/risk-preview",payload)[0]==403
        assert post("/api/mt5/risk-preview",payload,origin+".evil")[0]==403
        assert post("/api/mt5/risk-preview",payload,origin)[0]==400
        assert post("/api/mt5/risk-preview",{**payload,"order":True},origin)[0]==400
        api=FakeAPI();api.tick.time_msc=int(time.time()*1000)
        s.mt5_config=CFG;s.mt5_adapter._connected=True;s.mt5_adapter._mt5=api
        code,data=post("/api/mt5/risk-preview",payload,origin)
        assert code==200 and data["valuation"]["valuation_receipt_id"]
        assert not data["valuation"]["execution_authorized"]
        assert post("/api/mt5/order",payload,origin)[0]==404
    finally:
        server.shutdown();t.join();server.server_close();s.tasks.close()

def test_valuation_links_only_fresh_same_account_inventory(tmp_path):
    from ict_smc_quant.demo_ledger import DemoLedger,capture_demo_exposure
    d=DemoLedger(tmp_path/"db")
    api=FakeAPI();api.positions_get=lambda:();api.orders_get=lambda:();api.history_deals_get=lambda *_:()
    r=capture_demo_exposure(api,CFG,clock=lambda:NOW);inventory=d.record(r)
    valuation=d.record_valuation(calc(api))
    assert valuation["inventory_receipt_id"]==inventory
    assert not valuation["broker_risk_authorized"]
    d.record_failure(r["account_id"],now=NOW,reason="session_changed")
    other=d.record_valuation(calc(api))
    assert other["inventory_receipt_id"] is None
    assert "fresh_inventory_receipt_missing" in other["blockers"]
