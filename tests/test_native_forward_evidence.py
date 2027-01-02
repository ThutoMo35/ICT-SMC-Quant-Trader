import json
from pathlib import Path
import pytest
from ict_smc_quant.native_adaptive_check import prepare, verify, VERSION
from ict_smc_quant.native_adaptive_service import install, SCOPE, HEARTBEAT
from ict_smc_quant.native_forward_evidence import review

NOW=1700000000

@pytest.fixture
def env(tmp_path):
    common=tmp_path/"common";common.mkdir()
    data=tmp_path/"terminal";(data/"MQL5"/"Scripts").mkdir(parents=True)
    install(common,data,server="MetaQuotes-Demo",login="1234")
    token=(common/SCOPE).read_text().splitlines()[1]
    (common/HEARTBEAT).write_text(f"{token}\n{NOW}\nready\n")
    return common,data

def receipt(env,*,login="1234",issued=NOW,blocked=False,eq=100000):
    common,data=env
    nonce=prepare(common,data,server="MetaQuotes-Demo",login=login,symbol="XAUUSD",side="buy",now=issued)["challenge"]
    # Valid native adaptive geometry: measured gross exposure, .5% candidate
    # stop cap, 1.5% aggregate stress cap; no actual orders.
    if blocked:
        ints=[1,0,0,0,0,-1,-1,-1,-1,-1]
        nums=[eq,500,-1,-1,600000,6,-1,-1,-1,-1,-1,-1,-1,-1,1600,-1,-1,-1,-1,2000,eq-2000,eq*.015]
        status="blocked_existing_stress_budget"
    else:
        ints=[0,0,1,1,1,0,0,1,2,0]
        # hypothetical notional 100000, stress fraction .005, margin 200
        nums=[eq,0,100,100,0,100000/eq,.1,2000,2000.2,1999,2003,200,
              eq-200,eq,0,500,.005,.015/.005,.2,0,eq,eq*.015]
        status="check_passed"
    path=common/f"ICTSMC_native_adaptive_{nonce}.reply"
    path.write_text("\n".join([VERSION,nonce,"MetaQuotes-Demo",login,"XAUUSD","buy",str(issued+1),"demo",status,
                  "|".join(map(str,ints)),"|".join(map(str,nums)),"END"])+"\n")
    result=verify(common,nonce,now=issued+2)
    return nonce,result,path

def test_review_uses_consumed_receipts_without_new_requests(env):
    n,_,_=receipt(env,blocked=True)
    m,r,_=receipt(env,issued=NOW+60)
    k,_,_=receipt(env,issued=NOW+120,eq=100015)
    common,_=env
    before={x.name:x.read_bytes() for x in common.iterdir()}
    out=review(common,now=NOW+100000)
    assert out["historical_checks"]==3
    assert out["historical_check_passed"]==2
    assert out["first_flat_diagnostic_reference"]["receipt_sha256"]==r["receipt_sha256"]
    assert out["observed_account_equity_change"]==15
    assert out["native_service_current_status"]=="service_not_ready"
    assert not out["official_baseline_verified"] and not out["strategy_pnl_verified"]
    assert not out["execution_authorized"] and not out["forward_profitability_verified"]
    assert {x.name:x.read_bytes() for x in common.iterdir()}==before

def test_tampering_invalidates_baseline_and_is_not_a_fresh_verification(env):
    n,r,path=receipt(env)
    path.write_bytes(path.read_bytes()+b"\n")
    out=review(env[0],now=NOW+5000)
    assert out["invalid_archives"]==1 and out["first_flat_diagnostic_reference"] is None
    assert out["status"]=="archive_review_incomplete"
    with pytest.raises(ValueError,match="consumed"):verify(env[0],n,now=NOW+2)

def test_other_scopes_ignored_and_unconsumed_ignored(env):
    receipt(env,login="9999")
    prepare(*env,server="MetaQuotes-Demo",login="1234",symbol="EURUSD",side="buy",now=NOW)
    out=review(env[0],now=NOW+5)
    assert out["other_scope_ignored"]==1 and out["historical_checks"]==0
    assert out["first_flat_diagnostic_reference"] is None
    assert "9999" not in json.dumps(out)

def test_malformed_marker_and_future_receipt_not_accepted(env):
    n,r,_=receipt(env,issued=NOW+100)
    assert review(env[0],now=NOW)["invalid_archives"]==1
    marker=env[0]/f"ICTSMC_native_adaptive_{n}.consumed"
    marker.write_text(json.dumps({"challenge":n,"receipt_sha256":r["receipt_sha256"],"order_authority":True}))
    assert review(env[0],now=NOW+1000)["invalid_archives"]==1
