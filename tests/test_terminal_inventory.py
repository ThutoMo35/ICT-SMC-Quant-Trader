import json
import subprocess
from types import SimpleNamespace

import pytest
from ict_smc_quant.terminal_inventory import discover_terminals, project_broker_observations

P5 = r"D:\Broker A MT5\terminal64.exe"
P4 = r"C:\Program Files (x86)\Broker B MT4\terminal.exe"


def row(path, pid, product, label=None):
    return dict(path=path,pid=pid,name="terminal64.exe" if not path else path.split("\\")[-1],
                product=product,description=label,publisher="MetaQuotes")


def run_payload(rows, incomplete=False):
    def run(args, **kw):
        assert args[0].endswith("powershell.exe")
        assert kw["timeout"]==8 and kw["shell"] is False
        assert "CommandLine" not in args[-1] and "Start-Process" not in args[-1]
        return SimpleNamespace(stdout=json.dumps(dict(rows=rows,incomplete=incomplete)))
    return run


def test_multiple_instances_and_installed_distinguished_without_guessing():
    rows=[row(P5,101,"MetaTrader 5"),row(P5,102,"MetaTrader 5"),
          row(P5,None,"MetaTrader 5"),row(P4,None,"MetaTrader 4"),
          row(None,103,None),row(r"D:\other\terminal64.exe",104,"Other application")]
    out=discover_terminals(windows=True, runner=run_payload(rows))
    assert out["status"]=="observed" and out["execution_authorized"] is False
    assert [(r["platform"],r["state"],r["pid"]) for r in out["terminals"]]==[
        ("MT4","installed_not_running",None),("MT5","running",101),("MT5","running",102),
        ("unknown","running",103),("unknown","running",104)]
    assert all(r["broker_name"] is None and r["account_mode"]=="unknown" for r in out["terminals"])


def test_mt4_running_and_metadata_not_filename():
    r=discover_terminals(windows=True,runner=run_payload([row(P4,1,"MetaTrader 4"),
        row(r"D:\MT5 32-bit\terminal.exe",2,"MetaTrader 5"),
        row(r"D:\bad\terminal64.exe",3,"MetaTrader 4","MetaTrader 5")]))
    assert [(x["pid"],x["platform"]) for x in r["terminals"]]==[(1,"MT4"),(2,"MT5"),(3,"unknown")]


@pytest.mark.parametrize("error",[subprocess.TimeoutExpired("ps",8),OSError(),ValueError()])
def test_unavailable_is_not_empty_inventory(error):
    def run(*args,**kwargs): raise error
    assert discover_terminals(windows=True,runner=run)["status"]=="unavailable"


def test_non_windows_does_not_spawn():
    def run(*args,**kw): pytest.fail("must not run")
    assert discover_terminals(windows=False,runner=run)["status"]=="unsupported_host"


def test_duplicate_or_invalid_pid_rejected_and_partial_visible():
    assert discover_terminals(windows=True,runner=run_payload([row(P4,1,"MetaTrader 4"),row(P5,1,"MetaTrader 5")]))["status"]=="unavailable"
    assert discover_terminals(windows=True,runner=run_payload([],True))["status"]=="partial"
    assert discover_terminals(windows=True,runner=run_payload([row(P4,False,"MT4")]))["status"]=="unavailable"


def test_broker_evidence_only_fresh_paired_scope_no_identity_leak():
    s=dict(terminal="MT4",is_demo=True,broker_company="Broker X",server="RealName-Demo",
           received_epoch=100.,heartbeat_interval_ms=5000,login="12345",password="never")
    r=project_broker_observations({"MT4":s,"MT5":None},now=101.)
    assert r[0]["broker_name"]=="Broker X" and r[0]["account_mode"]=="demo"
    assert r[0]["instance_pid"] is None and "12345" not in json.dumps(r)
    assert project_broker_observations({"MT4":s},now=121.)==[]
    assert project_broker_observations({"MT4":s},now=99.)==[]
    assert project_broker_observations({"MT5":s},now=101.)==[]
    s["is_demo"]=False
    assert project_broker_observations({"MT4":s},now=101.)==[]


def test_native_hint_is_unattested_scope_bound_and_redacted(monkeypatch,tmp_path):
    from ict_smc_quant import native_adaptive_service as svc
    from ict_smc_quant.terminal_inventory import native_server_hint
    monkeypatch.setattr(svc,"_scope",lambda p:("private-token","MetaQuotes-Demo","private-login"))
    monkeypatch.setattr(svc,"status",lambda p,now=None:{"status":"service_ready","demo_scope_ready":True})
    r=native_server_hint(common=tmp_path,now=100.)
    assert r["server_name"]=="MetaQuotes-Demo" and r["broker_name"] is None
    assert r["evidence"]=="local_native_heartbeat_unattested"
    assert "private-" not in json.dumps(r)
    monkeypatch.setattr(svc,"status",lambda p,now=None:{"status":"service_not_ready","demo_scope_ready":False})
    assert native_server_hint(common=tmp_path,now=100.) is None


def test_inventory_endpoint_does_not_call_adapter_and_redacts_stale(monkeypatch,tmp_path):
    import http.client
    import time
    from threading import Thread
    from http.server import ThreadingHTTPServer
    from ict_smc_quant import terminal_inventory
    from ict_smc_quant.broker_manager import BrokerManagerState,make_handler
    from ict_smc_quant.telemetry import TelemetryStore
    s=BrokerManagerState(TelemetryStore(tmp_path/"telemetry.sqlite3"))
    s.mt4_snapshot=dict(terminal="MT4",is_demo=True,broker_company="B",server="S",
                        login="12345",received_epoch=time.time())
    def forbidden(*a,**kw): pytest.fail("discovery must not initialize or connect")
    s.mt5_adapter._library=forbidden
    monkeypatch.setattr(terminal_inventory,"discover_terminals",lambda:discover_terminals(windows=False))
    monkeypatch.setattr(terminal_inventory,"native_server_hint",lambda:None)
    server=ThreadingHTTPServer(("127.0.0.1",0),make_handler(s))
    t=Thread(target=server.serve_forever,daemon=True);t.start()
    def get(path,host=None):
        c=http.client.HTTPConnection("127.0.0.1",server.server_port,timeout=3)
        try:
            c.request("GET",path,headers={"Host":host} if host else {})
            r=c.getresponse();return r.status,json.loads(r.read())
        finally:c.close()
    try:
        status,r=get("/api/terminals")
        assert status==200 and r["broker_observations"][0]["server_name"]=="S"
        assert "12345" not in json.dumps(r)
        assert get("/api/terminals?launch=true")[0]==400
        assert get("/api/terminals","evil.invalid")[0]==403
        s.terminal_inventory_lock.acquire()
        try:assert get("/api/terminals")[1]["status"]=="busy"
        finally:s.terminal_inventory_lock.release()
        s.mt4_snapshot["received_epoch"]-=100
        assert get("/api/terminals")[1]["broker_observations"]==[]
    finally:
        server.shutdown();t.join();server.server_close();s.tasks.close()


def test_real_windows_inventory_smoke():
    import os
    if os.name!="nt":
        pytest.skip("requires Windows process/registry host")
    result=discover_terminals()
    assert result["status"] in {"observed","partial"}
    assert result["execution_authorized"] is False


def test_existing_adapters_discover_without_init_or_arbitrary_instance(monkeypatch):
    from ict_smc_quant import terminal_inventory
    from ict_smc_quant.broker_connection import MetaTrader5ReadOnlyAdapter,MT4ReadOnlyBridgeAdapter
    rows=[row(P4,111,"MetaTrader 4"),row(P5,112,"MetaTrader 5"),
          row(r"D:\Broker C\terminal64.exe",113,"MetaTrader 5")]
    monkeypatch.setattr(terminal_inventory,"discover_terminals",lambda:discover_terminals(windows=True,runner=run_payload(rows)))
    m5=MetaTrader5ReadOnlyAdapter()
    m5._library=lambda:pytest.fail("discover must not initialize MT5")
    for disc in (m5.discover(),MT4ReadOnlyBridgeAdapter().discover()):
        assert disc.installed and not disc.logged_in and disc.broker_name is None
    assert m5.discover().terminal_path is None
    assert MT4ReadOnlyBridgeAdapter().discover().terminal_path==P4
