"""Portfolio data is drawn from one explicit broker telemetry scope."""
from http.server import ThreadingHTTPServer
from threading import Thread
from urllib.parse import urlencode
from urllib.request import urlopen
from urllib.error import HTTPError
from types import SimpleNamespace
import json
import pytest
from ict_smc_quant.telemetry import TelemetryStore, stable_account_id
from ict_smc_quant.broker_manager import make_handler


@pytest.fixture
def evidence(tmp_path):
    store=TelemetryStore(tmp_path/"portfolio.db")
    base=dict(terminal="MT5",server="Fixture-Server",broker_company="Fixture Broker",currency="USD")
    def snapshot(login, **kw):
        store.record_account_snapshot({**base,"login":login,**kw},{})
        return stable_account_id("MT5",base["server"],login)
    def trade(login,ticket,pnl,**kw):
        store.record_closed_trade({**base,"login":login,"ticket":ticket,"instrument":"EURUSD",
            "gross_pnl":pnl,"closed_at_utc":"2026-12-25T01:00:00+00:00",**kw})
        return stable_account_id("MT5",base["server"],login)
    one=snapshot("private-login-one")
    trade("private-login-one","1",12,commission=-1,costs_complete=False)
    trade("private-login-one","2",5,commission=-.5,costs_complete=False,strategy_id="reported-tag")
    two=snapshot("private-login-two",currency="EUR")
    three=trade("private-login-three","1",-2,costs_complete=True)
    mixed=snapshot("private-login-four",currency="EUR")
    trade("private-login-four","1",4,costs_complete=True)
    server=ThreadingHTTPServer(("127.0.0.1",0),make_handler(SimpleNamespace(telemetry=store)))
    thread=Thread(target=server.serve_forever,daemon=True);thread.start()
    def get(path,**query):
        url=f"http://127.0.0.1:{server.server_port}"+path+("?"+urlencode(query) if query else "")
        try:r=urlopen(url,timeout=4)
        except HTTPError as e:r=e
        with r:return r.status,json.loads(r.read())
    try:yield store,get,(one,two,three,mixed)
    finally:server.shutdown();server.server_close();thread.join(timeout=5)


def test_account_options_include_trade_only_and_no_raw_identity(evidence):
    store,get,(one,two,three,mixed)=evidence
    code,result=get("/api/telemetry/accounts")
    assert code==200
    assert result["account_count"]==4==store.summary()["account_count"]
    indexed={a["account_id"]:a for a in result["accounts"]}
    assert set(indexed)=={one,two,three,mixed}
    assert indexed[one]["currencies"]==["USD"] and indexed[one]["closed_records"]==2
    assert indexed[two]["currencies"]==["EUR"] and indexed[two]["closed_records"]==0
    assert indexed[three]["closed_records"]==1
    assert indexed[one]["platforms"]==["MT5"] and indexed[one]["last_observed_utc"].endswith("+00:00")
    assert indexed[mixed]["currencies"]==["EUR","USD"]
    for secret in ("private-login","Fixture-Server","Fixture Broker"):
        assert secret not in json.dumps(result)


def test_portfolio_performance_scope_and_attribution(evidence):
    _,get,(one,two,three,mixed)=evidence
    code,r=get("/api/telemetry/performance",account_id=one,starting_equity=1000)
    assert code==200
    assert r["performance"]["net_pnl"]==15.5
    assert r["performance"]["profit_factor"] is None
    assert r["performance"]["profit_factor_status"]=="NO_LOSSES"
    assert r["net_pnl_status"]=="PARTIAL_COSTS_NOT_FINAL"
    assert r["unattributed_closed_records"]==1
    assert r["reported_tag_closed_records"]==1
    assert r["strategy_attribution_verified"] is False
    assert r["history_first_close_utc"]=="2026-12-25T01:00:00+00:00"
    assert r["history_last_close_utc"]=="2026-12-25T01:00:00+00:00"
    assert r["execution_authorized"] is False
    code,r=get("/api/telemetry/performance",account_id=one,starting_equity=1000,strategy_id="unattributed")
    assert code==200 and r["performance"]["trade_count"]==1 and r["performance"]["net_pnl"]==11
    assert r["unattributed_closed_records"]==1 and r["reported_tag_closed_records"]==0
    code,r=get("/api/telemetry/performance",account_id=two,starting_equity=1000)
    assert code==200 and r["net_pnl_status"]=="NO_TRADE_DATA" and r["history_first_close_utc"] is None
    code,r=get("/api/telemetry/performance",account_id=three,starting_equity=1000)
    assert code==200 and r["performance"]["profit_factor"]==0
    assert get("/api/telemetry/performance",account_id=mixed,starting_equity=1000)[0]==400


def test_empty_accounts_list(tmp_path):
    store=TelemetryStore(tmp_path/"empty.db")
    assert store.account_options()=={"account_count":0,"accounts":[]}


def test_performance_uses_real_chronological_offsets(tmp_path):
    store=TelemetryStore(tmp_path/"chronology.db")
    base=dict(terminal="MT5",server="Demo",login="42",broker_company="Fixture",currency="USD",
              instrument="EURUSD",costs_complete=True)
    store.record_closed_trade(dict(base,ticket="1",gross_pnl=100,closed_at_utc="2026-12-25T01:00:00+00:00"))
    store.record_closed_trade(dict(base,ticket="2",gross_pnl=-50,closed_at_utc="2026-12-25T02:30:00+02:00"))
    r=store.performance_for_account(stable_account_id("MT5","Demo","42"),1000)
    assert r["history_first_close_utc"]=="2026-12-25T00:30:00+00:00"
    assert r["history_last_close_utc"]=="2026-12-25T01:00:00+00:00"
    assert r["performance"]["max_drawdown_pct"]==pytest.approx(.05)
    store.record_closed_trade(dict(base,ticket="3",gross_pnl=1,closed_at_utc="2026-12-25T03:00:00"))
    with pytest.raises(ValueError,match="timezone"):
        store.performance_for_account(stable_account_id("MT5","Demo","42"),1000)


def test_unknown_currency_does_not_disclose_metadata_or_claim_metrics(tmp_path):
    store=TelemetryStore(tmp_path/"unknown.db")
    store.record_account_snapshot(dict(terminal="MT5",login="42",server="Demo",currency="invalid currency field"),{})
    account=stable_account_id("MT5","Demo","42")
    assert store.account_options()["accounts"][0]["currencies"]==["UNKNOWN"]
    with pytest.raises(ValueError,match="currency"):
        store.performance_for_account(account,1000)


def test_ambiguous_performance_query_rejected(evidence):
    _,get,(one,*_)=evidence
    assert get("/api/telemetry/performance?account_id="+one+"&starting_equity=1000&starting_equity=0")[0]==400
    assert get("/api/telemetry/performance",account_id=one,starting_equity=1000,unexpected="value")[0]==400
