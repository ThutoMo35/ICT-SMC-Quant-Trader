from datetime import datetime,timezone
from types import SimpleNamespace as NS
import sqlite3
import pytest
from ict_smc_quant.broker_order_check import check_demo_candidate
from ict_smc_quant.broker_risk_preview import preview,_tick
from ict_smc_quant.broker_account_risk import capture_account_risk
from ict_smc_quant.demo_ledger import DemoLedger,capture_demo_exposure
from test_broker_account_risk import InventoryAPI,CFG,NOW

class CheckAPI(InventoryAPI):
    TRADE_ACTION_DEAL=1
    ORDER_TIME_GTC=0
    ORDER_FILLING_FOK=0
    ORDER_FILLING_IOC=1
    ORDER_FILLING_RETURN=2
    def __init__(self):
        super().__init__()
        self.positions=[];self.orders=[]
        self.info.trade_exemode=2;self.info.filling_mode=1
        self.requests=[];self.retcode=0;self.mutate=None
    def order_check(self,request):
        self.requests.append(dict(request))
        if self.mutate:self.mutate(self,request)
        fields=dict(order=0,position=0,position_by=0,expiration=0,stoplimit=0.,price=0.)
        fields.update(request)
        return NS(retcode=self.retcode,request=NS(**fields),balance=10000.,equity=9999.,profit=-1.,margin=10.,margin_free=9989.,margin_level=99990.)
    def order_send(self,*args,**kwargs):raise AssertionError("cannot submit")

def ready(path,api):
    clock=lambda:NOW
    l=DemoLedger(path)
    inv,risk=capture_account_risk(api,CFG,clock=clock);l.record(inv);r=l.record_account_risk(risk)
    v=l.record_valuation(preview(api,CFG,symbol="EURUSD.a",side="buy",volume=.01,stop=1.199,target=1.203,clock=clock))
    ob=capture_demo_exposure(api,CFG,clock=clock)
    d=l.evaluate_candidate_risk(v["account_id"],r["risk_receipt_id"],v["valuation_receipt_id"],
        observed_inventory=ob,current_quote=_tick(api,v["symbol"],NOW),current_inventory_quotes=r["quote_receipts"],
        current_inventory_contracts=r["contract_receipts"],current_candidate_contract=v["contract_receipt"],now=NOW)
    assert d["projection"] is not None and not d["execution_authorized"]
    return l,v,d,ob

def evaluate(api,v,d,ob):
    return check_demo_candidate(api,CFG,valuation=v,decision=d,expected_inventory=ob,clock=lambda:NOW)

def test_order_check_exact_demo_persisted_without_order_or_authorization(tmp_path):
    api=CheckAPI();l,v,d,ob=ready(tmp_path/"db",api)
    check=evaluate(api,v,d,ob)
    assert check["check_status"]=="check_passed" and check["check_retcode"]==0
    assert check["broker_check_passed"] and not check["order_submitted"] and not check["execution_authorized"]
    assert len(api.requests)==1 and "price" not in api.requests[0] and api.requests[0]["sl"]==1.199
    stored=l.record_order_check(check)
    assert l.record_order_check(check)==stored
    with pytest.raises(ValueError,match="contradicts"):l.record_order_check(dict(check,request={**check["request"],"volume":1.0}))
    assert DemoLedger(tmp_path/"db").order_check_status(v["account_id"],now=NOW)["status"]=="check_passed"
    with sqlite3.connect(tmp_path/"db") as db:assert db.execute("SELECT COUNT(*) FROM demo_order_check_receipts").fetchone()[0]==1
    assert not l.order_check_status(v["account_id"],now=NOW)["fill_verified"]

def test_broker_rejection_and_unknown_not_accepted(tmp_path):
    api=CheckAPI();l,v,d,ob=ready(tmp_path/"db",api)
    api.retcode=10019
    r=evaluate(api,v,d,ob)
    assert r["check_status"]=="check_rejected" and not r["broker_check_passed"]
    api.order_check=lambda req:None
    r=evaluate(api,v,d,ob)
    assert r["check_status"]=="check_unknown" and not r["execution_authorized"]

def test_scope_switch_movement_and_echo_mismatch_fail_closed(tmp_path):
    api=CheckAPI();l,v,d,ob=ready(tmp_path/"db",api)
    api.mutate=lambda api,req:req.update(sl=1.198)
    r=evaluate(api,v,d,ob)
    assert r["check_status"]=="check_echo_mismatch"
    api.mutate=lambda api,req:setattr(api.tick,"ask",1.20011)
    r=evaluate(api,v,d,ob)
    assert r["check_status"]=="check_invalidated"
    api.tick.ask=1.20010
    api.mutate=lambda api,req:setattr(api.account,"trade_mode",2)
    with pytest.raises(PermissionError):evaluate(api,v,d,ob)

def test_tampered_receipts_missing_fill_mode_or_real_account_never_call(tmp_path):
    api=CheckAPI();l,v,d,ob=ready(tmp_path/"db",api)
    with pytest.raises(ValueError):evaluate(api,dict(v,stop=1.198),d,ob)
    api.info.filling_mode=0
    with pytest.raises(ValueError,match="fill policy"):evaluate(api,v,d,ob)
    api.account.trade_mode=2
    with pytest.raises(PermissionError):evaluate(api,v,d,ob)
    assert not api.requests

def test_manager_endpoint_same_origin_and_actual_check_receipt(tmp_path,monkeypatch):
    import http.client,json
    from http.server import ThreadingHTTPServer
    from threading import Thread
    from ict_smc_quant.broker_manager import BrokerManagerState,make_handler
    from ict_smc_quant.telemetry import TelemetryStore
    from datetime import datetime as RealDateTime
    api=CheckAPI();api.tick.time_msc=int(RealDateTime.now(timezone.utc).timestamp()*1000)
    state=BrokerManagerState(TelemetryStore(tmp_path/"http.db"))
    state.mt5_config=CFG;state.mt5_adapter._mt5=api;state.mt5_adapter._connected=True
    server=ThreadingHTTPServer(("127.0.0.1",0),make_handler(state))
    t=Thread(target=server.serve_forever,daemon=True);t.start()
    origin=f"http://127.0.0.1:{server.server_port}"
    def post(payload,approved=True):
        c=http.client.HTTPConnection("127.0.0.1",server.server_port,timeout=10)
        try:
            h={"Content-Type":"application/json"}
            if approved:h["Origin"]=origin
            c.request("POST","/api/mt5/order-check",json.dumps(payload),h)
            r=c.getresponse();return r.status,json.loads(r.read())
        finally:c.close()
    payload=dict(symbol="EURUSD.a",side="buy",volume=.01,stop=1.199,target=1.203)
    try:
        assert post(payload,False)[0]==403
        assert post(dict(payload,order_send=True))[0]==400
        status,out=post(payload)
        assert status==200,out
        assert out["order_check"]["check_status"]=="check_passed"
        assert not out["order_check"]["order_submitted"]
        assert len(api.requests)==1
    finally:
        server.shutdown();server.server_close();t.join();state.tasks.close()


def test_cli_uses_selected_state_dir_and_never_dispatches(tmp_path,monkeypatch,capsys):
    from ict_smc_quant.broker_cli import check_interactive
    import os
    api=CheckAPI();api.tick.time_msc=int(datetime.now(timezone.utc).timestamp()*1000)
    adapter=NS(_connected=True,_library=lambda:api)
    answers=iter(("EURUSD.a","buy","0.01","1.199","1.203"))
    monkeypatch.setattr("builtins.input",lambda _:next(answers))
    old=os.environ.get("ICTSMC_TASK_HISTORY_DB")
    path=tmp_path/"state"
    assert check_interactive(adapter,CFG,path)==0
    assert path.joinpath("telemetry.sqlite3").is_file()
    assert path.joinpath("diagnostics.sqlite3").is_file()
    assert os.environ.get("ICTSMC_TASK_HISTORY_DB")==old
    assert "Order submitted: NO" in capsys.readouterr().out
    assert len(api.requests)==1
