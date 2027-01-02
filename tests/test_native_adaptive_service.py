import time
import pytest
from ict_smc_quant.native_adaptive_service import install,status,run,script_bytes,SCOPE,HEARTBEAT,QUEUE,SCRIPT,VERSION
from ict_smc_quant.native_adaptive_check import VERSION as CHECK_VERSION
NOW=1700000000

@pytest.fixture
def env(tmp_path):
    common=tmp_path/"Common"/"Files";common.mkdir(parents=True)
    data=tmp_path/"terminal";(data/"MQL5").mkdir(parents=True)
    return common,data

def setup(env):
    common,data=env;v=install(common,data,server="MetaQuotes-Demo",login="1234")
    assert (data/"MQL5"/"Services"/SCRIPT).exists() and not v["service_started"]
    token=(common/SCOPE).read_text().splitlines()[1]
    (common/HEARTBEAT).write_text(f"{token}\n{NOW}\nready\n")
    return token

def test_service_generator_reuses_one_check_and_no_dispatch():
    source=script_bytes().decode()
    assert "#property service" in source and "#property script_show_inputs" not in source
    assert source.count("OrderCheck(request,result)")==1
    assert "attempt<3" in source and 'e.called!=0||e.status!="blocked_changed_before_check"' in source
    assert "while(!IsStopped())" in source and "ProcessChallenge(nonce,login,server)" in source
    assert "login!=expected_login||server!=expected_server" in source
    assert "OrderSend(" not in source and "OrderSendAsync(" not in source

def test_scope_install_is_idempotent_and_refuses_other_account(env):
    setup(env);common,data=env
    assert install(common,data,server="MetaQuotes-Demo",login="1234")["status"]=="native_service_installed"
    with pytest.raises(ValueError,match="another account"):
        install(common,data,server="MetaQuotes-Demo",login="999")

def test_fresh_heartbeat_and_stale_or_wrong_scope(env):
    token=setup(env);common,_=env
    assert status(common,now=NOW+5)["status"]=="service_ready"
    assert status(common,now=NOW+20)["status"]=="service_not_ready"
    (common/HEARTBEAT).write_text("a"*32+f"\n{NOW}\nready\n")
    assert status(common,now=NOW)["status"]=="service_not_ready"

def test_no_active_service_creates_no_request(env):
    setup(env);common,_=env
    v=run(common,symbol="XAUUSD",side="buy",clock=lambda:NOW+30)
    assert v["status"]=="service_not_ready" and not (common/QUEUE).exists()

def test_roundtrip_uses_new_nonce_and_auto_verifies(env):
    token=setup(env);common,_=env
    def fake_poll(_):
        version,got_token,nonce=(common/QUEUE).read_text().splitlines()
        assert version==VERSION and got_token==token
        request=(common/f"ICTSMC_native_adaptive_{nonce}.req").read_text().splitlines()
        assert request[:6]==[CHECK_VERSION,nonce,"MetaQuotes-Demo","1234","XAUUSD","buy"]
        nums=[100000,500,-1,-1,600000,6,-1,-1,-1,-1,-1,-1,-1,-1,1501,-1,-1,-1,-1,2000,98000,1500]
        lines=[CHECK_VERSION,nonce,"MetaQuotes-Demo","1234","XAUUSD","buy",str(NOW),"demo","blocked_existing_stress_budget",
               "1|0|0|0|0|-1|-1|-1|-1|-1","|".join(map(str,nums)),"END"]
        (common/f"ICTSMC_native_adaptive_{nonce}.reply").write_text("\n".join(lines)+"\n")
    v=run(common,symbol="XAUUSD",side="buy",clock=lambda:NOW,sleeper=fake_poll)
    assert v["status"]=="blocked_existing_stress_budget" and v["transport"]=="native_background_service"
    assert not v["order_submitted"] and not v["order_authority"]

def test_pending_request_not_superseded(env):
    token=setup(env);common,_=env;nonce="b"*32
    (common/QUEUE).write_text(f"{VERSION}\n{token}\n{nonce}\n")
    (common/f"ICTSMC_native_adaptive_{nonce}.req").write_text(f"{CHECK_VERSION}\n{nonce}\nMetaQuotes-Demo\n1234\nXAUUSD\nbuy\n{NOW}\n")
    with pytest.raises(ValueError,match="prior request pending"):
        run(common,symbol="XAUUSD",side="buy",clock=lambda:NOW+1)
