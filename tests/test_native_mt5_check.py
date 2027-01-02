import pytest
from ict_smc_quant.native_mt5_check import prepare,verify,script_bytes,VERSION,SCRIPT
from ict_smc_quant.durable_risk import MAX_LIMITS
NOW=1700000000

@pytest.fixture
def env(tmp_path):
    common=tmp_path/"Common"/"Files";common.mkdir(parents=True)
    data=tmp_path/"terminal";(data/"MQL5"/"Scripts").mkdir(parents=True)
    return common,data

def start(env,side="buy"):
    return prepare(*env,server="MetaQuotes-Demo",login="1234",symbol="EURUSD",side=side,now=NOW)["challenge"]

def response(env,nonce,status="check_passed",ints=None,nums=None,**patch):
    ints=ints or [0,0,1,1,1,0,0,1,2,0]
    nums=nums or [100000,0,10,10,0,.011,.01,1.1,1.1002,1.099,1.103,2,99998,99999]
    lines=[VERSION,nonce,"MetaQuotes-Demo","1234","EURUSD","buy",str(NOW+5),"demo",status,
           "|".join(map(str,ints)),"|".join(map(str,nums)),"END"]
    for k,v in patch.items():lines[int(k)]=v
    (env[0]/f"ICTSMC_native_check_{nonce}.reply").write_text("\n".join(lines)+"\n",encoding="ascii")

def test_generated_source_uses_canonical_limits_and_no_submission():
    s=script_bytes().decode()
    assert "OrderCheck(request,result)" in s and s.count("OrderCheck(")==1
    for marker in ("__GROSS_LEVERAGE__","__DAILY_FRACTION__","__TRADE_FRACTION__","OrderSend(","OrderSendAsync(","CTrade","WebRequest(","#import"):
        assert marker not in s
    assert f"e.projected_leverage>{MAX_LIMITS.gross_leverage}" in s
    assert f"e.candidate_loss/e.equity>{MAX_LIMITS.trade_fraction}" in s
    assert "Scope(login,server)" in s and "keys==keys2" in s

def test_passed_non_authorizing_receipt_and_replay(env):
    n=start(env);response(env,n)
    v=verify(env[0],n,now=NOW+10)
    assert v["check_called"] and v["broker_check_passed"] and v["check_retcode"]==0
    assert v["observations_stable"]
    for k in ("order_authority","order_submitted","fill_verified","broker_risk_authorized","execution_authorized","official_baseline_verified","persistent_risk_reservation_created"):
        assert v[k] is False
    with pytest.raises(ValueError,match="consumed"):verify(env[0],n,now=NOW+10)

def test_existing_oversized_exposure_blocks_without_call(env):
    n=start(env)
    response(env,n,status="blocked_existing_gross_leverage",ints=[1,0,0,0,0,-1,-1,-1,-1,-1],
             nums=[100000,537,-1,-1,598000,5.98,-1,-1,-1,-1,-1,-1,-1,-1])
    v=verify(env[0],n,now=NOW+10)
    assert v["projected_gross_leverage"]==5.98 and not v["check_called"] and v["check_retcode"] is None

@pytest.mark.parametrize("status,flags",[
    ("check_rejected",[0,0,1,0,1,10027,4752,1,2,0]),
    ("check_invalidated",[0,0,1,0,0,0,0,1,2,0]),
    ("check_unknown",[0,0,1,0,1,0,4752,1,2,0]),
])
def test_failed_native_check_status(env,status,flags):
    n=start(env);response(env,n,status,ints=flags)
    v=verify(env[0],n,now=NOW+10)
    assert v["check_called"] and not v["broker_check_passed"] and not v["order_authority"]

@pytest.mark.parametrize("patch",[{"1":"a"*32},{"3":"9999"},{"7":"live"},{"6":str(NOW+200)},
    {"9":"0|0|1|1|0|0|0|1|2|0"},{"9":"0|0|1|1|1|10027|0|1|2|0"},
    {"10":"100000|0|600|600|0|0.01|0.01|1.1|1.1002|1.099|1.103|2|99998|99999"},
    {"10":"100000|0|10|10|0|2|0.01|1.1|1.1002|1.099|1.103|2|99998|99999"},
    {"10":"100000|0|10|10|0|0.01|0.01|1.1|1.1002|1.2|1.103|2|99998|99999"}])
def test_invalid_or_unsafe_receipts_fail(env,patch):
    n=start(env);response(env,n,**patch)
    with pytest.raises(ValueError):verify(env[0],n,now=NOW+10)

def test_no_overwrite_of_other_native_source(env):
    start(env)
    script=env[1]/"MQL5"/"Scripts"/SCRIPT
    script.write_text("unrelated local source")
    with pytest.raises(ValueError,match="refusing overwrite"):start(env)
