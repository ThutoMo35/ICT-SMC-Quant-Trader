import os
from pathlib import Path
import pytest

from ict_smc_quant.native_mt5_probe import prepare,verify,NONCE,SCRIPT,VERSION

NOW=1_700_000_000

@pytest.fixture
def env(tmp_path):
    common=tmp_path/"Common"/"Files"; common.mkdir(parents=True)
    data=tmp_path/"terminal"; (data/"MQL5"/"Scripts").mkdir(parents=True)
    return common,data

def start(env):
    common,data=env
    result=prepare(common,data,server="MetaQuotes-Demo",login="1234",symbol="EURUSD",now=NOW)
    assert NONCE.fullmatch(result["challenge"]) and not result["order_authority"]
    return result["challenge"]

def response(env,nonce,**changes):
    common,_=env
    vals=[VERSION,nonce,"MetaQuotes-Demo","1234","EURUSD",str(NOW+5),"demo","6416",
          "USD","100000","100000","100000","500","0","0","1","1.1","1.1002","1700000000000","END"]
    for k,v in changes.items(): vals[int(k)]=v
    (common/f"ICTSMC_native_{nonce}.reply").write_text("\n".join(vals)+"\n",encoding="ascii")
    return vals

def test_snapshot_and_replay(env):
    nonce=start(env)
    response(env,nonce)
    result=verify(env[0],nonce,now=NOW+10)
    assert result["status"]=="native_demo_snapshot_observed"
    assert result["account_match"] and result["demo"] and result["tick_available"]
    assert result["equity"]==100000 and result["bid"]==1.1
    assert not result["order_authority"] and not result["quote_freshness_verified"]
    assert "1234" not in str(result)
    with pytest.raises(ValueError,match="consumed"):
        verify(env[0],nonce,now=NOW+10)

@pytest.mark.parametrize("changes",[
    {"1":"a"*32},{"2":"wrong"},{"3":"9876"},{"4":"XAUUSD"},{"5":str(NOW+100)},
    {"6":"real"},{"9":"NaN"},{"12":"0"},{"13":"-1"},{"15":"2"},{"16":"1.2"},
    {"18":"0"},{"19":"PARTIAL"}
])
def test_reject_corrupt_or_mismatched(env,changes):
    nonce=start(env); response(env,nonce,**changes)
    with pytest.raises(ValueError):
        verify(env[0],nonce,now=NOW+10)
    assert not (env[0]/f"ICTSMC_native_{nonce}.consumed").exists()

def test_malformed_and_expired(env):
    nonce=start(env)
    response(env,nonce)
    with pytest.raises(ValueError,match="expired"):
        verify(env[0],nonce,now=NOW+1000)
    (env[0]/f"ICTSMC_native_{nonce}.reply").write_text("partial")
    with pytest.raises(ValueError,match="malformed"):
        verify(env[0],nonce,now=NOW+10)

def test_missing_quote_still_account_observation(env):
    nonce=start(env)
    response(env,nonce,**{"15":"0","16":"0","17":"0","18":"0"})
    v=verify(env[0],nonce,now=NOW+10)
    assert v["account_match"] and not v["tick_available"] and v["bid"] is None
    assert not v["order_authority"]

@pytest.mark.parametrize("server,login,symbol",[("demo","1234","EURUSD"),("MetaQuotes-Demo","abc","EURUSD"),("MetaQuotes-Demo","1234","../x")])
def test_scope_guard(env,server,login,symbol):
    with pytest.raises(ValueError):
        prepare(*env,server=server,login=login,symbol=symbol,now=NOW)

def test_no_overwrite_and_source_has_no_order_or_network_ops(env):
    common,data=env
    start(env)
    path=data/"MQL5"/"Scripts"/SCRIPT
    src=path.read_text()
    for forbidden in ("OrderSend(", "OrderCheck(", "CTrade", "WebRequest(", "Socket", "#import"):
        assert forbidden not in src
    assert "ACCOUNT_TRADE_MODE_DEMO" in src and "ExactDemo(login,server)" in src
    path.write_text("existing local script")
    with pytest.raises(ValueError,match="refusing overwrite"):
        start(env)
    assert path.read_text()=="existing local script"

def test_reject_symlink_response(env):
    nonce=start(env)
    common,_=env
    private=common/"unrelated"; private.write_text("dummy")
    path=common/f"ICTSMC_native_{nonce}.reply"
    try: path.symlink_to(private)
    except OSError: pytest.skip("symlink unavailable")
    with pytest.raises(ValueError,match="redirected"):
        verify(common,nonce,now=NOW+10)
