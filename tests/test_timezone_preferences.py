from datetime import datetime,timezone,timedelta
import json
import sqlite3
import time

import pytest

from ict_smc_quant.timezone_preferences import DEFAULT_DISPLAY_ZONE, normalize_display_zone, timezone_view
from ict_smc_quant.telemetry import TelemetryStore
from ict_smc_quant.temporal import session_schedule,current_context
from ict_smc_quant.market_context import daily_trading_plan


def at(month):
    return datetime(2026,month,6,23,30,tzinfo=timezone.utc)


def test_default_locked_and_auto_hint_does_not_change(tmp_path):
    store=TelemetryStore(tmp_path/"telemetry.sqlite")
    assert current_context().local.utcoffset()==timedelta(hours=2)
    for month in (1,7):
        p=store.display_timezone()
        assert p=={"display_zone":DEFAULT_DISPLAY_ZONE,"source":"default","updated_at_utc":None}
        v=timezone_view(p,now=at(month),host_offset_minutes=-420)
        assert v["utc_offset"]=="+02:00"
        assert v["host_offset_hint"]=="-07:00"
        assert v["display_now"].endswith("+02:00")
        assert store.display_timezone()==p
        assert v["execution_authorized"] is False


def test_persistent_explicit_change_and_reset(tmp_path):
    path=tmp_path/"telemetry.sqlite"
    store=TelemetryStore(path)
    p=store.set_display_timezone("America/New_York")
    assert p["source"]=="user_selected" and p["updated_at_utc"]
    assert TelemetryStore(path).display_timezone()==p
    with pytest.raises(ValueError):store.set_display_timezone("../UTC")
    assert TelemetryStore(path).display_timezone()==p
    assert timezone_view(p,now=at(1))["utc_offset"]=="-05:00"
    assert timezone_view(p,now=at(7))["utc_offset"]=="-04:00"
    p=store.set_display_timezone("GMT+2")
    assert p["display_zone"]==DEFAULT_DISPLAY_ZONE
    assert TelemetryStore(path).display_timezone()==p


@pytest.mark.parametrize("zone", [None,True,"","../UTC","/etc/localtime","America/../UTC","Not/AZone","GMT+25","Africa/Gaborone\n","localtime"])
def test_bad_zone_never_persists(tmp_path,zone):
    store=TelemetryStore(tmp_path/"telemetry.sqlite")
    before=store.display_timezone()
    with pytest.raises(ValueError):store.set_display_timezone(zone)
    assert store.display_timezone()==before


def test_timezone_change_only_changes_display_not_market_or_risk_logic():
    base=session_schedule(at(7))
    alt=session_schedule(at(7),"America/New_York")
    assert base["display_zone"]==DEFAULT_DISPLAY_ZONE
    assert base["session_profile"]==alt["session_profile"]
    assert [(s["open_utc"],s["close_utc"],s["active"]) for s in base["sessions"]]==[(s["open_utc"],s["close_utc"],s["active"]) for s in alt["sessions"]]
    assert base["sessions"][0]["open_local"]!=alt["sessions"][0]["open_local"]
    plan=daily_trading_plan(at(7),display_zone="America/New_York")
    default=daily_trading_plan(at(7))
    assert plan["display_zone"]=="America/New_York" and default["date_local"]!=plan["date_local"]
    assert plan["sessions"]["display_zone"]=="America/New_York"
    assert plan["paper_risk_limits"]==default["paper_risk_limits"]
    assert plan["watchlist"]==default["watchlist"]


def test_persistent_preference_endpoint_and_queued_plan_snapshot(tmp_path):
    import http.client
    from threading import Thread
    from http.server import ThreadingHTTPServer
    from ict_smc_quant.broker_manager import BrokerManagerState,make_handler
    s=BrokerManagerState(TelemetryStore(tmp_path/"telemetry.sqlite"))
    server=ThreadingHTTPServer(("127.0.0.1",0),make_handler(s))
    t=Thread(target=server.serve_forever,daemon=True);t.start()
    origin=f"http://127.0.0.1:{server.server_port}"
    def request(path,body=None,origin_header=None):
        c=http.client.HTTPConnection("127.0.0.1",server.server_port,timeout=5)
        try:
            headers={"Content-Type":"application/json"}
            if origin_header:headers["Origin"]=origin_header
            c.request("GET" if body is None else "POST",path,json.dumps(body) if body is not None else None,headers)
            r=c.getresponse();return r.status,json.loads(r.read())
        finally:c.close()
    try:
        assert request("/api/timezone")[1]["display_zone"]==DEFAULT_DISPLAY_ZONE
        assert request("/api/timezone",{"display_zone":"America/New_York"})[0]==403
        assert request("/api/timezone",{"display_zone":"America/New_York","detected":True},origin)[0]==400
        assert request("/api/timezone?override=1")[0]==400
        assert request("/api/timezone",{"display_zone":"America/New_York"},origin)[0]==200
        assert request("/api/status")[1]["session_context"]["display_zone"]=="America/New_York"
        code,j=request("/api/tasks",{"kind":"daily_plan","display_zone":"UTC"},origin)
        assert code==202 and j["display_zone"]=="America/New_York"
        request("/api/timezone",{"display_zone":"GMT+2"},origin)
        for _ in range(100):
            jobs=request("/api/tasks")[1]["tasks"]
            job=next(x for x in jobs if x["id"]==j["id"])
            if job["state"]=="completed":break
            time.sleep(.01)
        assert job["state"]=="completed"
        assert job["result"]["display_zone"]=="America/New_York"
        assert request("/api/status")[1]["session_context"]["display_zone"]==DEFAULT_DISPLAY_ZONE
    finally:
        server.shutdown();t.join();server.server_close();s.tasks.close()


def test_corrupted_saved_preference_not_silently_overwritten(tmp_path):
    path=tmp_path/"telemetry.sqlite"
    store=TelemetryStore(path)
    store.set_display_timezone("Europe/London")
    with sqlite3.connect(path) as db:db.execute("UPDATE display_timezone_preferences SET display_zone='bad-zone'")
    with pytest.raises(ValueError):store.display_timezone()
    assert sqlite3.connect(path).execute("SELECT display_zone FROM display_timezone_preferences").fetchone()[0]=="bad-zone"
