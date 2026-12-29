import json
import http.client
from threading import Thread
from http.server import ThreadingHTTPServer
from ict_smc_quant.broker_manager import make_handler
from ict_smc_quant.native_evidence_status import native_evidence_summary
from test_native_forward_evidence import env, receipt, NOW


def test_unconfigured_or_invalid_path_no_details(monkeypatch,tmp_path):
    monkeypatch.setenv("ICTSMC_NATIVE_COMMON_DIR",str(tmp_path/"missing"))
    out=native_evidence_summary(now=NOW)
    assert out["archive_status"] in ("not_configured","unavailable")
    assert out["historical_checks"] is None
    assert out["heartbeat_fresh"] is None
    assert str(tmp_path) not in json.dumps(out)
    assert out["execution_authorized"] is False


def test_archive_redaction_scope_and_read_only(env,monkeypatch):
    receipt(env,blocked=True)
    receipt(env,issued=NOW+60)
    common,_=env
    monkeypatch.setenv("ICTSMC_NATIVE_COMMON_DIR",str(common))
    before={x.name:x.read_bytes() for x in common.iterdir()}
    out=native_evidence_summary(now=NOW+100)
    assert out["archive_status"]=="archive_review_complete"
    assert out["historical_checks"]==2 and out["historical_check_passed"]==1
    assert out["service_status"]=="service_not_ready" and out["heartbeat_fresh"] is False
    assert out["latest_historical_observed_at"] is not None
    assert out["actual_fill_verified"] is False and out["order_authority"] is False
    assert not set(out)&{"history","first_flat_diagnostic_reference","latest_historical_check","equity","login","server","observed_account_equity_change"}
    assert "MetaQuotes-Demo" not in json.dumps(out)
    assert {x.name:x.read_bytes() for x in common.iterdir()}==before


def test_archive_tampering_reported_not_zeroed(env,monkeypatch):
    _,_,path=receipt(env)
    path.write_bytes(path.read_bytes()+b"\n")
    monkeypatch.setenv("ICTSMC_NATIVE_COMMON_DIR",str(env[0]))
    out=native_evidence_summary(now=NOW+100)
    assert out["archive_status"]=="archive_review_incomplete"
    assert out["invalid_archives"]==1 and out["historical_checks"]==0
    assert not out["official_baseline_verified"] and not out["forward_profitability_verified"]


def test_actual_loopback_endpoint_no_client_path_or_post(env,monkeypatch):
    receipt(env)
    monkeypatch.setenv("ICTSMC_NATIVE_COMMON_DIR",str(env[0]))
    server=ThreadingHTTPServer(("127.0.0.1",0),make_handler(None))
    t=Thread(target=server.serve_forever,daemon=True); t.start()
    try:
        conn=http.client.HTTPConnection("127.0.0.1",server.server_port,timeout=3)
        conn.request("GET","/api/native-evidence?common-dir=ignored")
        reply=conn.getresponse(); data=json.loads(reply.read())
        assert reply.status==200 and reply.getheader("Cache-Control")=="no-store"
        assert data["historical_checks"]==1
        assert data["order_submitted"] is False
        conn.request("GET","/api/native-evidence",headers={"Host":"evildomain.example"})
        reply=conn.getresponse(); reply.read(); assert reply.status==403
        conn.close()
    finally:
        server.shutdown();server.server_close();t.join(3)


def test_optional_market_service_only_redacted_readiness(env,monkeypatch):
    import sys,types
    receipt(env)
    monkeypatch.setenv("ICTSMC_NATIVE_COMMON_DIR",str(env[0]))
    name="ict_smc_quant.native_market_snapshot"
    monkeypatch.setitem(sys.modules,name,types.SimpleNamespace(status=lambda common,**kwargs:{
        "status":"market_service_ready","native_market_heartbeat_fresh":True,
        "order_authority":False,"secret":"not public"}, review_market_archive=lambda common,**kwargs:{
        "status":"local_market_archive_observed","validated_receipts":2,"invalid_receipts":0,
        "series":[{"symbol":"EURUSD","timeframe":"M15","requested_bars":100,"closed_bars":90,"series_status":"partial","nonuniform_bar_intervals":2,"local_observed_utc":"2023-11-14T00:00:00+00:00","quote_status":"server_clock_fresh","server_time_mapping_verified":False,"bid":123.4}]}))
    out=native_evidence_summary(now=NOW+10)
    assert out["market_service_status"]=="market_service_ready"
    assert out["market_heartbeat_fresh"] is True and out["historical_checks"]==1
    assert "secret" not in out and not out["order_authority"]
    assert out["market_validated_receipts"]==2 and out["market_series"][0]["closed_bars"]==90
    assert "bid" not in out["market_series"][0]
    def broken(common,**kwargs):raise ValueError("private account scope")
    monkeypatch.setitem(sys.modules,name,types.SimpleNamespace(status=broken))
    out=native_evidence_summary(now=NOW+10)
    assert out["market_service_status"]=="unknown" and out["historical_checks"]==1
    assert "private account" not in json.dumps(out)

def test_real_market_archive_backend_projection(env,monkeypatch):
    from ict_smc_quant import native_market_snapshot as market
    from ict_smc_quant.native_adaptive_service import SCOPE
    from test_native_market_snapshot import ready,fake_response
    common,data=env;receipt(env)
    token=(common/SCOPE).read_text().splitlines()[1];market_env=(common,data,token);ready(market_env)
    def poll(_):
        nonce=(common/market.QUEUE).read_text().splitlines()[2]
        fake_response(market_env,nonce,partial=True)
    market.run(common,symbol="XAUUSD",tf="H1",clock=lambda:NOW,sleeper=poll)
    monkeypatch.setenv("ICTSMC_NATIVE_COMMON_DIR",str(common))
    out=native_evidence_summary(now=NOW+100)
    assert out["market_validated_receipts"]==1
    assert out["market_series"][0]["closed_bars"]==3
    assert out["market_series"][0]["server_time_mapping_verified"] is False
    assert "bid" not in out["market_series"][0] and "login" not in json.dumps(out)
    assert out["market_service_status"]=="market_service_not_ready"
