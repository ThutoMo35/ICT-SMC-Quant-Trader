import json
from datetime import datetime
import pytest
from ict_smc_quant import native_market_snapshot as market
from ict_smc_quant import native_adaptive_service as service
NOW=1700000000

@pytest.fixture
def env(tmp_path):
    common=tmp_path/"Common"/"Files";common.mkdir(parents=True)
    data=tmp_path/"terminal";(data/"MQL5").mkdir(parents=True)
    service.install(common,data,server="MetaQuotes-Demo",login="1234")
    token=(common/service.SCOPE).read_text().splitlines()[1]
    (common/service.HEARTBEAT).write_text(f"{token}\n{NOW}\nready\n")
    return common,data,token

def ready(env):
    common,_,token=env
    (common/market.HEARTBEAT).write_text(f"{market.VERSION}\n{token}\n{NOW}\nready\n")

def fake_response(env,nonce,*,tf="H1",partial=False,stale=False,mutate=None):
    common,_,_=env
    wanted=market.PERIODS[tf][1];period=market.PERIODS[tf][0]
    n=3 if partial else wanted
    server=NOW+7200;current=server-server%period
    tick=(server-10 if stale else server)*1000
    out=[market.VERSION,nonce,"MetaQuotes-Demo","1234","XAUUSD",tf,str(NOW),str(NOW),
         str(server),"demo",f"Q|{'stale' if stale else 'server_clock_fresh'}|{tick}|100.1|100.2|.01|.01|2|10|5",
         f"S|{'partial' if partial else 'requested_count_observed'}|{wanted}|{n}|{current}"]
    out += [f"B|{current-period*(n-i)}|100|101|99|100.5|5|10|0" for i in range(n)]
    out+=["END"]
    if mutate:mutate(out)
    (common/f"ICTSMC_native_market_{nonce}.reply").write_text("\n".join(out)+"\n")

def test_generator_and_idempotent_install_does_not_change_old_source(env):
    common,data,_=env;old=(data/"MQL5"/"Services"/service.SCRIPT).read_bytes()
    r=market.install(common,data)
    assert r==market.install(common,data)
    assert (data/"MQL5"/"Services"/service.SCRIPT).read_bytes()==old
    s=market.script_bytes().decode()
    assert s.count("void OnStart()")==1 and s.count("OrderCheck(request,result)")==1
    handler=s[s.index("void ProcessMarketSnapshot"):s.index("void Heartbeat")]
    assert "OrderCheck(" not in handler and "CopyRates(symbol,tf,0,wanted+1,rates)" in handler
    assert "got-1" in handler and "Scope(login,server)" in handler and "OrderSend(" not in s
    assert "ICTSMC_adaptive_service.lock" in s

def test_old_service_not_market_ready_and_no_request(env):
    assert market.status(env[0],now=NOW)["status"]=="market_service_not_ready"
    r=market.run(env[0],symbol="XAUUSD",tf="H1",clock=lambda:NOW)
    assert r["status"]=="market_service_not_ready"
    assert not (env[0]/market.QUEUE).exists()

def test_actual_format_roundtrip_writes_private_sanitized_snapshot(env,tmp_path):
    ready(env);common,_,_=env
    folder=tmp_path/"data"
    def poll(_):
        v,token,nonce=(common/market.QUEUE).read_text().splitlines()
        assert v==market.VERSION
        fake_response(env,nonce)
    r=market.run(common,symbol="XAUUSD",tf="H1",state_dir=folder,clock=lambda:NOW,sleeper=poll)
    assert r["status"]=="native_market_snapshot_observed" and r["closed_bars"]==160
    assert r["terminal_clock_offset_estimate_seconds"]==7200
    assert not r["server_time_mapping_verified"] and not r["existing_strategy_data_eligible"]
    assert not r["order_authority"] and not r["order_submitted"]
    snapshot=json.loads(next(folder.glob("*.json")).read_text())
    assert len(snapshot["bars"])==160 and "login" not in snapshot and "server" not in snapshot
    assert snapshot["bars"][-1]["server_open_raw"]<snapshot["forming_server_open_raw"]
    n=(common/market.QUEUE).read_text().splitlines()[2]
    with pytest.raises(ValueError,match="consumed"):market.verify(common,n,now=NOW)

def test_partial_and_stale_quote_reported_honestly(env):
    ready(env)
    def poll(_):
        n=(env[0]/market.QUEUE).read_text().splitlines()[2]
        fake_response(env,n,partial=True,stale=True)
    r=market.run(env[0],symbol="XAUUSD",tf="H1",clock=lambda:NOW,sleeper=poll)
    assert r["status"]=="native_market_snapshot_partial" and r["quote_status"]=="stale" and r["closed_bars"]==3

@pytest.mark.parametrize("mutate",[
    lambda out:out.__setitem__(3,"9999"),
    lambda out:out.__setitem__(9,"live"),
    lambda out:out.__setitem__(12,out[12].replace("|100|101|99|","|100|90|99|")),
    lambda out:out.__setitem__(12,"B|"+out[11].split("|")[-1]+"|100|101|99|100.5|5|10|0"),
    lambda out:out.__setitem__(11,out[11].replace("|160|160|","|160|159|")),
])
def test_invalid_actual_response_is_rejected(env,mutate):
    ready(env)
    def poll(_):
        n=(env[0]/market.QUEUE).read_text().splitlines()[2]
        fake_response(env,n,mutate=mutate)
    with pytest.raises(ValueError):
        market.run(env[0],symbol="XAUUSD",tf="H1",clock=lambda:NOW,sleeper=poll)

def test_market_archive_read_only_no_account_or_raw_quotes(env):
    ready(env)
    def poll(_):
        n=(env[0]/market.QUEUE).read_text().splitlines()[2]
        fake_response(env,n,partial=True)
    market.run(env[0],symbol="XAUUSD",tf="H1",clock=lambda:NOW,sleeper=poll)
    before={x.name:x.read_bytes() for x in env[0].iterdir()}
    r=market.review_market_archive(env[0],now=NOW+86400)
    assert r["validated_receipts"]==1 and r["series"][0]["closed_bars"]==3
    assert "bid" not in r["series"][0] and "login" not in json.dumps(r)
    assert not r["current_quote_verified"] and not r["time_mapping_verified"]
    assert {x.name:x.read_bytes() for x in env[0].iterdir()}==before
    reply=next(env[0].glob("ICTSMC_native_market_*.reply"));reply.write_text(reply.read_text()+"\n")
    r=market.review_market_archive(env[0],now=NOW+86400)
    assert r["invalid_receipts"]==1 and not r["series"]
