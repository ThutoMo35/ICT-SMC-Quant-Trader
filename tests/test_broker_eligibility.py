import json
from datetime import timedelta
import sqlite3
from concurrent.futures import ThreadPoolExecutor
import pytest

from ict_smc_quant.broker_account_risk import capture_account_risk
from ict_smc_quant.broker_risk_preview import preview
from ict_smc_quant.demo_ledger import DemoLedger,capture_demo_exposure
from test_broker_account_risk import InventoryAPI,NOW,CFG,flat


def evidence(path,*,api=None,volume=.01,now=NOW):
    api=api or InventoryAPI();ledger=DemoLedger(path)
    receipt,risk=capture_account_risk(api,CFG,clock=lambda:now)
    ledger.record(receipt);r=ledger.record_account_risk(risk)
    v=ledger.record_valuation(preview(api,CFG,symbol="EURUSD.a",side="buy",volume=volume,
                                      stop=1.199,target=1.203,clock=lambda:now))
    quote=(api.tick.time_msc,api.tick.bid,api.tick.ask)
    return ledger,r,v,receipt,quote,api


def evaluate(ledger,r,v,inventory,quote,*,now=NOW,account=None,current_inventory_quotes=None,current_inventory_contracts=None,current_candidate_contract=None):
    return ledger.evaluate_candidate_risk(account or r["account_id"],r["risk_receipt_id"],v["valuation_receipt_id"],
                         observed_inventory=inventory,current_quote=quote,
                         current_inventory_quotes=r["quote_receipts"] if current_inventory_quotes is None else current_inventory_quotes,
                         current_inventory_contracts=r["contract_receipts"] if current_inventory_contracts is None else current_inventory_contracts,
                         current_candidate_contract=v["contract_receipt"] if current_candidate_contract is None else current_candidate_contract,now=now)


def test_gross_aggregate_risk_bound_to_exact_same_account_evidence(tmp_path):
    d,r,v,i,q,_=evidence(tmp_path/"db")
    result=evaluate(d,r,v,i,q)
    p=result["projection"]
    assert p["candidate_gross_stop_loss"]==pytest.approx(1.1)
    assert p["aggregate_gross_stop_loss"]==pytest.approx(5.1)
    assert p["projected_gross_notional_account"]==pytest.approx(5999.7)
    assert p["free_margin_after_estimate"]==pytest.approx(9890.)
    assert p["projected_observed_daily_loss_fraction"] is None
    assert result["status"]=="blocked" and not result["execution_authorized"]
    assert not result["persistent_risk_reservation_created"]
    assert "verified_cost_gap_and_slippage_reserve_missing" in result["blockers"]
    assert "actual_broker_bound_risk_reservations_uncommissioned" in result["blockers"]


def test_high_gross_risk_and_leverage_are_reported_not_authorized(tmp_path):
    d,r,v,i,q,_=evidence(tmp_path/"db",volume=.5)
    result=evaluate(d,r,v,i,q)
    assert "trade_gross_risk_exceeds_paper_ceiling" in result["blockers"]
    assert "projected_gross_leverage_exceeds_ceiling" in result["blockers"]
    assert not result["execution_authorized"]


def test_unknown_existing_exposure_is_not_zero(tmp_path):
    api=InventoryAPI();api.positions[0].sl=0
    d,r,v,i,q,_=evidence(tmp_path/"db",api=api)
    result=evaluate(d,r,v,i,q)
    assert result["projection"]["aggregate_gross_stop_loss"] is None
    assert "gross_stop_loss_unverified" in result["blockers"]


@pytest.mark.parametrize("seconds",[-1,6])
def test_future_or_stale_receipts_cannot_yield_projection(tmp_path,seconds):
    d,r,v,i,q,_=evidence(tmp_path/"db")
    result=evaluate(d,r,v,i,q,now=NOW+timedelta(seconds=seconds))
    assert result["projection"] is None
    assert "risk_or_valuation_receipt_stale" in result["blockers"]


def test_wrong_account_does_not_reveal_projection_or_body(tmp_path):
    d,r,v,i,q,_=evidence(tmp_path/"db")
    result=evaluate(d,r,v,i,q,account="acct-other")
    assert result["projection"] is None and result["status"]=="blocked"
    assert "scoped_evidence_missing" in result["blockers"]


def test_quote_and_inventory_changes_block_projection(tmp_path):
    d,r,v,i,q,_=evidence(tmp_path/"db")
    changed=dict(i,orders=[])
    assert "current_broker_inventory_not_confirmed" in evaluate(d,r,v,changed,q)["blockers"]
    assert "candidate_quote_changed_or_stale" in evaluate(d,r,v,i,(q[0],q[1],q[2]+.0001))["blockers"]


def test_newer_inventory_or_session_invalidation_blocks(tmp_path):
    d,r,v,i,q,api=evidence(tmp_path/"db")
    later=capture_demo_exposure(api,CFG,clock=lambda:NOW+timedelta(seconds=1))
    d.record(later)
    assert "same_inventory_receipt_required" in evaluate(d,r,v,later,q,now=NOW+timedelta(seconds=2))["blockers"]
    d.record_failure(r["account_id"],now=NOW+timedelta(seconds=3),reason="session_changed")
    assert "inventory_invalidated" in evaluate(d,r,v,later,q,now=NOW+timedelta(seconds=4))["blockers"]


@pytest.mark.parametrize("table,receipt_type", [("demo_account_risk_receipts","risk"),("demo_valuation_receipts","valuation")])
def test_modified_stored_receipt_fails_digest(tmp_path,table,receipt_type):
    path=tmp_path/"db";d,r,v,i,q,_=evidence(path)
    key=r["risk_receipt_id"] if receipt_type=="risk" else v["valuation_receipt_id"]
    with sqlite3.connect(path) as db:
        body=json.loads(db.execute(f"SELECT body FROM {table} WHERE receipt_id=?",(key,)).fetchone()[0])
        body["currency"]="JPY"
        db.execute(f"UPDATE {table} SET body=? WHERE receipt_id=?",(json.dumps(body),key))
    result=evaluate(d,r,v,i,q)
    assert result["projection"] is None and "receipt_integrity_unverified" in result["blockers"]


def test_legacy_risk_receipt_without_integrity_cannot_be_used(tmp_path):
    path=tmp_path/"db";d,r,v,i,q,_=evidence(path)
    with sqlite3.connect(path) as db:
        db.execute("DELETE FROM demo_account_risk_integrity WHERE receipt_id=?",(r["risk_receipt_id"],))
    assert d.account_risk_status(r["account_id"],now=NOW)["status"]=="integrity_unverified"
    assert evaluate(d,r,v,i,q)["projection"] is None


def test_repeat_concurrent_decision_is_idempotent_and_never_reserves(tmp_path):
    path=tmp_path/"db";d,r,v,i,q,_=evidence(path)
    with ThreadPoolExecutor(max_workers=4) as pool:
        results=list(pool.map(lambda _:evaluate(DemoLedger(path),r,v,i,q),range(4)))
    assert len({x["eligibility_receipt_id"] for x in results})==1
    assert all(not x["persistent_risk_reservation_created"] for x in results)
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT COUNT(*) FROM demo_risk_eligibility_receipts").fetchone()[0]==1


def test_terminal_combined_http_read_only_gate(tmp_path):
    import http.client
    import time
    from ict_smc_quant.broker_manager import BrokerManagerState,make_handler
    from ict_smc_quant.telemetry import TelemetryStore
    from threading import Thread
    from http.server import ThreadingHTTPServer
    from datetime import datetime,timezone
    s=BrokerManagerState(TelemetryStore(tmp_path/"db"))
    server=ThreadingHTTPServer(("127.0.0.1",0),make_handler(s));t=Thread(target=server.serve_forever,daemon=True);t.start()
    origin=f"http://127.0.0.1:{server.server_port}"
    payload={"symbol":"EURUSD.a","side":"buy","volume":.01,"stop":1.199,"target":1.203}
    def post(body,header=None,path="/api/mt5/risk-eligibility"):
        c=http.client.HTTPConnection("127.0.0.1",server.server_port,timeout=5)
        try:
            h={"Content-Type":"application/json"}
            if header:h["Origin"]=header
            c.request("POST",path,json.dumps(body),h);x=c.getresponse()
            return x.status,json.loads(x.read())
        finally:c.close()
    try:
        assert post(payload)[0]==403 and post(payload,origin+".evil")[0]==403
        assert post(payload,origin)[0]==400
        api=InventoryAPI();api.tick.time_msc=int(time.time()*1000)
        s.mt5_config=CFG;s.mt5_adapter._connected=True;s.mt5_adapter._mt5=api
        assert post(dict(payload,execution_authorized=True),origin)[0]==400
        code,body=post(payload,origin)
        assert code==200
        decision=body["decision"]
        assert decision["projection"]["aggregate_gross_stop_loss"]==pytest.approx(5.1)
        assert decision["eligibility_receipt_id"] and not decision["execution_authorized"] and not decision["persistent_risk_reservation_created"]
        assert post(payload,origin,path="/api/mt5/order")[0]==404
    finally:server.shutdown();t.join();server.server_close();s.tasks.close()

def test_tampered_prior_account_risk_cannot_seed_observed_peak(tmp_path):
    path=tmp_path/"db";d,r,v,i,q,api=evidence(path)
    with sqlite3.connect(path) as db:
        body=json.loads(db.execute("SELECT body FROM demo_account_risk_receipts WHERE receipt_id=?",(r["risk_receipt_id"],)).fetchone()[0])
        body["equity"]=999999999.
        db.execute("UPDATE demo_account_risk_receipts SET body=? WHERE receipt_id=?",(json.dumps(body),r["risk_receipt_id"]))
    at=NOW+timedelta(seconds=1)
    api.tick.time_msc=int(at.timestamp()*1000)
    inv,new=capture_account_risk(api,CFG,clock=lambda:at)
    d.record(inv);result=d.record_account_risk(new)
    assert result["observed_policy_day_peak_equity"] is None
    assert "prior_account_risk_receipt_integrity_unverified" in result["blockers"]

def test_any_inventory_quote_or_contract_change_blocks_candidate(tmp_path):
    d,r,v,i,q,_=evidence(tmp_path/"db")
    old=r["quote_receipts"]["EURUSD.a"]
    changed={"EURUSD.a":[old[0],old[1]+.0001,old[2]+.0001]}
    result=evaluate(d,r,v,i,q,current_inventory_quotes=changed)
    assert result["projection"] is None and "account_risk_quotes_changed_or_unverified" in result["blockers"]
    changed_contract={**v["contract_receipt"],"trade_contract_size":999}
    result=evaluate(d,r,v,i,q,current_candidate_contract=changed_contract)
    assert result["projection"] is None and "broker_contract_evidence_changed_or_unverified" in result["blockers"]
