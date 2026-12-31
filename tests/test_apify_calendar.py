from datetime import datetime, timedelta, timezone
from copy import deepcopy
import json
import pytest
from ict_smc_quant import apify_calendar as api
from ict_smc_quant.macro_calendar import calendar_context
from ict_smc_quant.secret_broker import provider_key_broker, APIFY_ENV
from ict_smc_quant.market_context import daily_plan_from_local_receipt

T = datetime(2026, 12, 30, 13, 30, tzinfo=timezone.utc)
FINISHED = T - timedelta(minutes=1)
RUN = "fixtureRun123"
ACT = "fixtureActor123"
DATA = "fixtureData123"


def row(category="CPI", country="US", when=T, **extra):
    return dict(country=country, category=category, releaseDateTime=when.isoformat(),
                impactStars=3, actualValue=150, firstPrintValue=120,
                previousValue=110, forecastValue=None, unit="Index",
                sourceUrl="https://fred.stlouisfed.org/release/50" if country=="US"
                else "https://www.ons.gov.uk/economy", **extra)


class Vault:
    def __init__(self): self.values = {}
    def find_secret(self, ref): return self.values.get(ref)
    def store_secret(self, ref, value): self.values[ref] = value
    def delete_secret(self, ref): self.values.pop(ref, None)


def broker(monkeypatch):
    monkeypatch.delenv(APIFY_ENV, raising=False)
    key = provider_key_broker(Vault())
    key.save_key("apify", "fixture-not-a-real-key")
    return key


def source(rows, *, actor_id=ACT, status="SUCCEEDED", count=None, finished=FINISHED):
    paths = []
    def fetch(path, token):
        assert token == "fixture-not-a-real-key"
        paths.append(path)
        if path == api.ACTOR_PATH:
            return {"data":{"id":ACT,"username":"amdcode","name":"economic-calendar-aggregator"}}, {}
        if path == "/v2/actor-runs/"+RUN:
            return {"data":{"id":RUN,"actId":actor_id,"status":status,
                            "defaultDatasetId":DATA,"finishedAt":finished.isoformat()}}, {}
        if path.startswith("/v2/datasets/"+DATA+"/items?"):
            return rows, {"x-apify-pagination-offset":"0",
                          "x-apify-pagination-count":str(len(rows)),
                          "x-apify-pagination-total":str(len(rows) if count is None else count)}
        pytest.fail("unapproved destination")
    return fetch, paths


def receipt(monkeypatch, rows, **kwargs):
    fetch, paths = source(rows, **kwargs)
    s = api.read_completed_run(broker(monkeypatch), RUN, approved=True, get_json=fetch, now=lambda:T)
    assert len(paths)==3
    return s


def primary(events=(), countries=("US","GB")):
    return {"provider":"impact_economic_calendar","retrieved_at":T.isoformat(),
            "requested_countries":list(countries),"data":{"start_date":"2026-12-30",
            "end_date":"2026-12-30","count":len(events),"releases":list(events)}}


def event(when=T, name="CPI"):
    return dict(release_id="primary-cpi", time_utc=when.isoformat(), country="US",
                name=name,status="scheduled", actual=999,consensus_forecast=None)


def overlay(s, p=None, at=T, sym="GBPUSD"):
    return calendar_context({"provider":"macro_calendar_overlay","primary":p,"apify":s},
                            as_of=at,instrument=sym)


def test_completed_run_exact_provider_binding_and_future_values_suppressed(monkeypatch):
    r = receipt(monkeypatch,[row(),row(when=T-timedelta(days=1))])
    body = api.verify_snapshot(r)
    assert body["dataset_rows"]==2
    assert body["events"][0]["latest_revised_value"]==150
    assert body["events"][0]["first_print_candidate"]==120
    assert body["events"][1]["latest_revised_value"] is None
    assert body["events"][1]["first_print_candidate"] is None
    assert r["calendar_verified"] is False and r["execution_authorized"] is False
    assert "fixture-not-a-real-key" not in json.dumps(r)


@pytest.mark.parametrize("args", [{"actor_id":"wrong"},{"status":"RUNNING"},{"count":2},
                                  {"finished":T+timedelta(minutes=1)}])
def test_wrong_run_or_partial_dataset_rejected(monkeypatch,args):
    fetch, paths=source([row()],**args)
    with pytest.raises(ValueError):
        api.read_completed_run(broker(monkeypatch),RUN,approved=True,get_json=fetch,now=lambda:T)
    if "count" not in args:
        assert len(paths)==2


def test_no_approval_and_bad_id_never_resolve_or_connect(monkeypatch):
    class Never:
        def resolve(self,**kw):pytest.fail("credential resolution attempted")
    with pytest.raises(PermissionError):
        api.read_completed_run(Never(),RUN,get_json=lambda *a:pytest.fail("network"))
    with pytest.raises(ValueError):
        api.read_completed_run(Never(),"../actor/runs",approved=True,get_json=lambda *a:pytest.fail("network"))


def test_redirect_response_never_followed(monkeypatch):
    calls=[]
    class Response:
        status=307
        def read(self,*a):pytest.fail("redirect body read")
    class Connection:
        def __init__(self,host,**kw):assert host=="api.apify.com"
        def request(self,method,path,headers):
            calls.append((method,path))
            assert headers["Authorization"]=="Bearer fixture"
        def getresponse(self):return Response()
        def close(self):pass
    monkeypatch.setattr(api.http.client,"HTTPSConnection",Connection)
    with pytest.raises(RuntimeError):
        api._get_json(api.ACTOR_PATH,"fixture")
    assert calls==[("GET",api.ACTOR_PATH)]


@pytest.mark.parametrize("field,value",[("sourceUrl","https://evil.invalid"),("country","JP"),
    ("category","WRONG"),("releaseDateTime","2026-12-30T13:30:00"),("actualValue",float("nan")),
    ("impactStars",True),("forecastValue",10)])
def test_invalid_rows_rejected(field,value):
    with pytest.raises(ValueError):
        api.normalize_rows([{**row(),field:value}])


def test_deduplicate_without_conflating_conflicts():
    assert len(api.normalize_rows([row(),row()]))==1
    with pytest.raises(ValueError):
        api.normalize_rows([row(),{**row(),"actualValue":151}])


def test_no_primary_and_uk_reference_can_never_clear_or_supply_actual(monkeypatch):
    s=receipt(monkeypatch,[row(),row(country="GB")])
    r=overlay(s)
    assert r["paper_review_clear"] is False and r["calendar_verified"] is False
    assert r["apify_overlay"]["reference_only"]==1
    assert r["apify_overlay"]["unmatched"]==1
    assert len(r["blackout"])==1
    assert r["blackout"][0]["actual"] is None and r["blackout"][0]["forecast"] is None
    assert r["execution_authorized"] is False


def test_match_and_discrepancy_no_duplicate_primary_event(monkeypatch):
    s=receipt(monkeypatch,[row()])
    r=overlay(s,primary([event()]))
    assert len(r["events"])==1 and r["apify_overlay"]["matched"]==1
    assert r["events"][0]["apify_time_corroborated"] and not r["paper_review_clear"]
    r=overlay(s,primary([event(T+timedelta(hours=1))]))
    assert len(r["events"])==2 and r["apify_overlay"]["time_disagreements"]==1
    assert not r["paper_review_clear"]
    assert not r["calendar_verified"]


def test_stale_and_modified_receipt_do_not_override_primary(monkeypatch):
    s=receipt(monkeypatch,[row()])
    r=overlay(s,primary(),at=T+timedelta(minutes=15))
    assert r["apify_overlay"]["status"]=="supplemental_stale_or_future"
    assert r["paper_review_clear"] # unchanged from still-fresh primary
    s["events"][0]["time_utc"]=(T+timedelta(hours=1)).isoformat()
    r=overlay(s,primary([event()]))
    assert r["apify_overlay"]["status"]=="supplemental_unavailable"
    assert not r["paper_review_clear"]


def test_uk_reference_date_does_not_blackout(monkeypatch):
    s=receipt(monkeypatch,[row(country="GB")])
    r=overlay(s,primary())
    assert r["paper_review_clear"] and r["apify_overlay"]["reference_only"]==1
    assert not r["blackout"]


def test_store_and_daily_plan_use_existing_overlay(monkeypatch,tmp_path):
    now=datetime.now(timezone.utc)
    fetch,_=source([row(when=now)],finished=now-timedelta(seconds=1))
    s=api.read_completed_run(broker(monkeypatch),RUN,approved=True,get_json=fetch,now=lambda:now)
    path=api.store_snapshot(s,tmp_path)
    assert path.name==api.FILENAME
    monkeypatch.setenv("ICT_SMC_DATA_DIR",str(tmp_path))
    plan=daily_plan_from_local_receipt()
    asset=next(a for a in plan["watchlist"] if a["symbol"]=="XAUUSD")
    assert asset["macro_context"]["apify_overlay"]["status"]=="supplemental_observation"
    assert asset["macro_context"]["blackout"] and asset["state"]=="abstain"
    assert plan["execution_authorized"] is False
    old=receipt(monkeypatch,[row()],finished=min(FINISHED,now-timedelta(days=1)))
    with pytest.raises(ValueError,match="Older run"):
        api.store_snapshot(old,tmp_path)


def test_local_import_approval_storage_and_no_remote_key_echo(tmp_path, monkeypatch):
    import http.client
    from http.server import ThreadingHTTPServer
    from threading import Thread
    from ict_smc_quant.broker_manager import BrokerManagerState, make_handler
    from ict_smc_quant.telemetry import TelemetryStore
    monkeypatch.setenv("ICT_SMC_DATA_DIR", str(tmp_path))
    state=BrokerManagerState(TelemetryStore(tmp_path/"telemetry.sqlite3"))
    state.provider_keys=broker(monkeypatch)
    s=receipt(monkeypatch,[row()])
    calls=[]
    def fake(broker, run_id, *, approved):
        assert run_id==RUN and approved is True
        calls.append(run_id)
        return s
    monkeypatch.setattr(api,"read_completed_run",fake)
    server=ThreadingHTTPServer(("127.0.0.1",0),make_handler(state))
    th=Thread(target=server.serve_forever,daemon=True);th.start()
    origin=f"http://127.0.0.1:{server.server_port}"
    payload={"action":"import_calendar","provider":"apify","run_id":RUN,"approved":True}
    def request(data,origin_header):
        conn=http.client.HTTPConnection("127.0.0.1",server.server_port,timeout=3)
        try:
            conn.request("POST","/api/provider-keys",json.dumps(data),{"Origin":origin_header,"Content-Type":"application/json"})
            response=conn.getresponse();raw=response.read()
            assert b"fixture-not-a-real-key" not in raw
            return response.status,json.loads(raw)
        finally:conn.close()
    try:
        assert request(payload,"https://other.invalid")[0]==403
        assert request({**payload,"approved":False},origin)[0]==403
        assert request({**payload,"provider":"financial-datasets"},origin)[0]==403
        assert request({**payload,"url":"https://other.invalid"},origin)[0]==400
        assert not calls and not (tmp_path/api.FILENAME).exists()
        with state.provider_key_lock:
            assert request(payload,origin)[0]==409
        status,result=request(payload,origin)
        assert status==200 and result["calendar_import"]=={"status":"supplemental_imported","events":1,"calendar_verified":False}
        assert result["execution_authorized"] is False and calls==[RUN]
        assert api.verify_snapshot(json.loads((tmp_path/api.FILENAME).read_text()))["run_id"]==RUN
    finally:
        server.shutdown();server.server_close();th.join(timeout=2);state.tasks.close()


def test_guarded_runtime_blocks_before_forecast_and_reservation(monkeypatch):
    from dataclasses import replace
    from ict_smc_quant.contracts import MarketBar
    from ict_smc_quant.reservations import ReservationBook
    from ict_smc_quant.risk_boundary import Limits, Proposal, Snapshot
    from ict_smc_quant.unified_runtime import UnifiedRuntime
    class EmptySource:
        def events(self, *, as_of):
            return ()
    bars = [MarketBar("XAUUSD","SIM","15m",T-i*timedelta(minutes=15),
                      T-(i-1)*timedelta(minutes=15),100,101,99,100)
            for i in range(45,0,-1)]
    bars[-1]=replace(bars[-1],low=98)
    book=ReservationBook(Snapshot("simulation",T,10000,10000,10000,0,0,10000,True,False),
                         Limits(.005,.015,.05,5,90))
    rt=UnifiedRuntime(book,"XAUUSD","SIM",quote_currency="USD",account_currency="USD",
                      max_spread=.2,round_trip_cost=1)
    s=receipt(monkeypatch,[row()])
    p=primary(countries=("US",))
    assert calendar_context(p,as_of=T,instrument="XAUUSD")["paper_review_clear"]
    def forbidden(*args):
        pytest.fail("macro veto did not precede forecast")
    result=rt.cycle(EmptySource(),bars,now=T,forecast=forbidden,rates=[],
                    proposal=Proposal("simulation","buy",99,97,10,1,1,2,50),target=103,
                    horizon_bars=4,macro_calendar={"provider":"macro_calendar_overlay","primary":p,"apify":s},
                    require_macro_evidence=True)
    assert result["trace"]["reason"]=="macro_calendar_unqualified"
    assert not rt.engine.events and result["execution_authorized"] is False


def test_vintage_envelope_reuses_apify_overlay_without_replacing_forecast(monkeypatch):
    from ict_smc_quant.macro_vintages import seal_snapshot, vintage_envelope
    s = receipt(monkeypatch,[row(when=T-timedelta(minutes=2))])
    pre_at = T-timedelta(minutes=3)
    event_at = T-timedelta(minutes=2)
    pre = primary([dict(event(event_at),actual=None,consensus_forecast=3)])
    pre["retrieved_at"] = pre_at.isoformat()
    post = primary([dict(event(event_at),status="released",actual=5,consensus_forecast=4)])
    v = vintage_envelope([seal_snapshot(pre),seal_snapshot(post)])
    r = overlay(s,v)
    assert r["apify_overlay"]["matched"] == 1 and len(r["events"]) == 1
    note = r["events"][0]
    assert note["surprise"] == 2 and note["actual"] == 5 and note["pre_release_forecast"] == 3
    assert not r["calendar_verified"] and not r["paper_review_clear"] and not r["execution_authorized"]
