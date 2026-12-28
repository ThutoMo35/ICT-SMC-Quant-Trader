from datetime import datetime,timedelta,timezone
from types import SimpleNamespace as NS
import sqlite3
import pytest

from ict_smc_quant.broker_account_risk import capture_account_risk,policy_day,MAX_VALUATIONS
from ict_smc_quant.demo_ledger import DemoLedger,capture_demo_exposure
from test_broker_risk_preview import FakeAPI,CFG

NOW=datetime(2026,12,28,17,0,tzinfo=timezone.utc)

class InventoryAPI(FakeAPI):
    POSITION_TYPE_BUY=0
    POSITION_TYPE_SELL=1
    ORDER_TYPE_BUY_LIMIT=2
    ORDER_TYPE_SELL_LIMIT=3
    ORDER_TYPE_BUY_STOP=4
    ORDER_TYPE_SELL_STOP=5
    ORDER_TYPE_BUY_STOP_LIMIT=6
    ORDER_TYPE_SELL_STOP_LIMIT=7
    DEAL_TYPE_BUY=0
    DEAL_TYPE_SELL=1
    DEAL_TYPE_BALANCE=2
    DEAL_TYPE_CREDIT=3
    DEAL_TYPE_COMMISSION=7
    def __init__(self):
        super().__init__()
        self.account.margin=100.;self.account.margin_free=9900.
        self.tick.time_msc=int(NOW.timestamp()*1000)
        self.positions=[NS(ticket=11,symbol="EURUSD.a",type=0,volume=.02,price_open=1.1999,sl=1.199,tp=1.203),
                        NS(ticket=12,symbol="EURUSD.a",type=1,volume=.01,price_open=1.201,sl=1.2011,tp=1.198)]
        self.orders=[NS(ticket=21,symbol="EURUSD.a",type=2,state=1,volume_current=.01,price_open=1.1995,sl=1.1985,tp=1.202)]
        self.deals=[]
    def positions_get(self):return tuple(self.positions)
    def orders_get(self):return tuple(self.orders)
    def history_deals_get(self,start,end):
        return tuple(d for d in self.deals if int(start.timestamp()*1000)<=d.time_msc<=int(end.timestamp()*1000))

def capture(api=None,now=NOW):
    return capture_account_risk(api or InventoryAPI(),CFG,clock=lambda:now)

def deal(ticket,kind,at,profit,commission=0,swap=0,fee=0):
    return NS(ticket=ticket,order=ticket,position_id=1,symbol="EURUSD.a",entry=1,type=kind,time_msc=int(at.timestamp()*1000),
              volume=.01,price=1.2,profit=profit,commission=commission,swap=swap,fee=fee)

def test_gross_positions_and_pending_order_risk_broker_currency():
    api=InventoryAPI();inv,result=capture(api)
    assert result["position_count"]==2 and result["order_count"]==1
    assert result["gross_stop_loss"]==pytest.approx(4.)
    assert result["gross_notional_account"]==pytest.approx(4799.6)
    assert result["estimated_pending_margin"]==pytest.approx(10.)
    assert result["margin_used"]==100 and result["free_margin"]==9900
    assert not result["gross_values_include_costs"] and not result["execution_authorized"]
    assert not result["broker_risk_ledger_reconciled"]
    assert len(api.calls)==4

def test_missing_stop_unknown_not_zero():
    api=InventoryAPI();api.positions[0].sl=0
    _,r=capture(api)
    assert r["gross_stop_loss"] is None
    assert r["gross_notional_account"]==pytest.approx(4799.6)
    assert "unprotected_stop_missing" in r["valuations"][0]["blockers"]
    assert not r["execution_authorized"]

def test_crossed_stop_and_unsupported_stop_limit_refuse_aggregate():
    api=InventoryAPI();api.positions[0].sl=1.21;api.orders[0].type=6
    _,r=capture(api)
    assert r["gross_stop_loss"] is None and r["estimated_pending_margin"] is None
    assert "stop_crossed_or_wrong_side" in r["valuations"][0]["blockers"]

def test_unknown_notional_conversion_not_invented():
    api=InventoryAPI();api.info.currency_profit="JPY"
    _,r=capture(api)
    assert r["gross_notional_account"] is None and r["gross_stop_loss"]==pytest.approx(4.)

def test_stale_market_quote_is_unknown():
    api=InventoryAPI();api.tick.time_msc-=6000
    _,r=capture(api)
    assert r["gross_stop_loss"] is None and r["gross_notional_account"] is None
    assert all(v["blockers"] for v in r["valuations"])

def test_inventory_changes_during_valuation_fail_closed():
    api=InventoryAPI()
    original=api.order_calc_profit
    def change(*args):
        api.positions=[]
        return original(*args)
    api.order_calc_profit=change
    with pytest.raises(ValueError,match="inventory changed"):
        capture(api)

@pytest.mark.parametrize("mode", [1,2,None,False])
def test_demo_identity_scope(mode):
    api=InventoryAPI();api.account.trade_mode=mode
    with pytest.raises(PermissionError):capture(api)
    assert not api.calls

def test_oversize_never_reported_flat():
    api=InventoryAPI()
    api.positions=[NS(ticket=i+1,symbol="EURUSD.a",type=0,volume=.01,price_open=1.2,sl=1.19,tp=1.22) for i in range(MAX_VALUATIONS+1)]
    api.orders=[]
    _,r=capture(api)
    assert r["position_count"]==MAX_VALUATIONS+1
    assert r["gross_stop_loss"] is None and not api.calls
    assert "inventory_valuation_bound_exceeded" in r["blockers"]

def test_policy_day_and_broker_deals_cashflow_separated():
    day,start=policy_day(NOW)
    assert day=="2026-12-28" and start==datetime(2026,12,27,22,tzinfo=timezone.utc)
    api=InventoryAPI()
    api.deals=[deal(1,0,NOW-timedelta(minutes=1),100,-2,-1,-.5),
               deal(2,2,NOW-timedelta(minutes=2),500),
               deal(3,99,NOW-timedelta(minutes=3),10),
               deal(4,1,start-timedelta(seconds=1),999)]
    _,r=capture(api);d=r["day_deal_classification"]
    assert d["trade_deals"]==1 and d["reported_trade_net"]==96.5
    assert d["reported_nontrade_net"]==500 and d["nontrade_deals"]==1
    assert d["unknown_deals"]==1 and d["unclassified_net"]==10
    assert not d["history_completeness_verified"]

def flat(now,eq):
    api=InventoryAPI();api.positions=[];api.orders=[]
    api.account.balance=eq;api.account.equity=eq;api.account.margin_free=eq;api.account.margin=0.
    return api

def persist(ledger,api,now):
    inventory,risk=capture(api,now)
    ledger.record(inventory)
    return ledger.record_account_risk(risk)

def test_persisted_reconciliation_opening_peak_and_cashflow_invalidates(tmp_path):
    path=tmp_path/"telemetry.db";d=DemoLedger(path)
    _,opening=policy_day(NOW)
    at=opening+timedelta(seconds=1)
    r=persist(d,flat(at,10000.),at)
    assert r["opening_equity_observed"]==10000. and not r["official_baseline_verified"]
    at=opening+timedelta(hours=1)
    r=persist(DemoLedger(path),flat(at,10100.),at)
    assert r["observed_policy_day_peak_equity"]==10100.
    at+=timedelta(hours=1)
    r=persist(DemoLedger(path),flat(at,9800.),at)
    assert r["observed_daily_loss_fraction"]==pytest.approx(.02)
    assert r["observed_drawdown_lower_bound_fraction"]==pytest.approx(1-9800/10100)
    assert "observed_daily_loss_exceeds_paper_ceiling" in r["blockers"]
    at+=timedelta(hours=1);api=flat(at,10500.)
    api.deals=[deal(1,2,at-timedelta(seconds=1),700)]
    r=persist(d,api,at)
    assert r["opening_equity_observed"] is None and r["observed_daily_loss_fraction"] is None
    assert "cashflow_invalidates_observed_baseline" in r["blockers"]

def test_no_fabricated_opening_equity_and_stale_risk_receipt(tmp_path):
    path=tmp_path/"db";d=DemoLedger(path)
    api=InventoryAPI();inv,result=capture(api)
    with pytest.raises(ValueError,match="inventory receipt"):
        d.record_account_risk(result)
    d.record(inv);r=d.record_account_risk(result)
    assert r["opening_equity_observed"] is None
    assert r["observed_policy_day_peak_equity"]==10000.
    assert not r["official_baseline_verified"]
    assert DemoLedger(path).record_account_risk(result)==r
    assert d.account_risk_status(r["account_id"],now=NOW+timedelta(seconds=1))["fresh"]
    assert not d.account_risk_status(r["account_id"],now=NOW+timedelta(seconds=6))["fresh"]
    d.record_failure(r["account_id"],now=NOW+timedelta(seconds=2),reason="session_changed")
    assert not d.account_risk_status(r["account_id"],now=NOW+timedelta(seconds=3))["fresh"]

def test_mismatched_inventory_and_newer_inventory_rejected(tmp_path):
    d=DemoLedger(tmp_path/"db");inv,r=capture()
    d.record(inv)
    with pytest.raises(ValueError,match="contradict"):
        d.record_account_risk({**r,"position_count":99})
    inv2=capture_demo_exposure(flat(NOW,10000.),CFG,clock=lambda:NOW+timedelta(seconds=1))
    d.record(inv2)
    with pytest.raises(ValueError,match="inventory receipt"):
        d.record_account_risk(r)

def test_account_scope_preview_route_restricts_origin_and_payload(tmp_path):
    from ict_smc_quant.broker_manager import BrokerManagerState,make_handler
    from ict_smc_quant.telemetry import TelemetryStore
    from threading import Thread
    from http.server import ThreadingHTTPServer
    import http.client,json
    s=BrokerManagerState(TelemetryStore(tmp_path/"db"))
    server=ThreadingHTTPServer(("127.0.0.1",0),make_handler(s));t=Thread(target=server.serve_forever,daemon=True);t.start()
    origin=f"http://127.0.0.1:{server.server_port}"
    def post(body,header=None):
        c=http.client.HTTPConnection("127.0.0.1",server.server_port,timeout=5)
        try:
            h={"Content-Type":"application/json"}
            if header:h["Origin"]=header
            c.request("POST","/api/mt5/account-risk",json.dumps(body),h);r=c.getresponse()
            return r.status,json.loads(r.read())
        finally:c.close()
    try:
        assert post({})[0]==403 and post({},origin+".evil")[0]==403
        assert post({"order_id":"bad"},origin)[0]==400
        assert post({},origin)[0]==400
        api=flat(datetime.now(timezone.utc),10000.);s.mt5_config=CFG;s.mt5_adapter._connected=True;s.mt5_adapter._mt5=api
        code,data=post({},origin)
        assert code==200 and data["account_risk"]["fresh"]
        assert data["account_risk"]["gross_stop_loss"]==0
        assert data["account_risk"]["opening_equity_observed"] is None
        assert not data["account_risk"]["execution_authorized"]
        api.account.trade_mode=2;api.shutdown=lambda:None
        assert post({},origin)[0]==400 and not s.mt5_adapter._connected
    finally:server.shutdown();t.join();server.server_close();s.tasks.close()

def test_tampered_linked_inventory_digest_is_rejected(tmp_path):
    path=tmp_path/"db";d=DemoLedger(path);inv,r=capture();digest=d.record(inv)
    import json
    with sqlite3.connect(path) as db:
        db.execute("UPDATE demo_exposure_receipts SET body=? WHERE receipt_id=?",
                   (json.dumps(dict(inv,equity=100000.)),digest))
    with pytest.raises(ValueError,match="digest"):
        d.record_account_risk(r)
