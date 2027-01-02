from datetime import datetime,timezone
import pytest
from ict_smc_quant.adaptive_exposure import autolot_preview,adverse_fraction,adaptive_shadow_gate,POLICY
from ict_smc_quant.risk_boundary import Proposal,Snapshot
from ict_smc_quant.native_adaptive_check import script_bytes,prepare,verify,VERSION

def args(**overrides):
    base=dict(equity=100000,used_margin=2000,free_margin=98000,existing_stop_loss=500,
              existing_stress_loss=900,existing_notional=450000,stop_loss_per_lot=1000,
              notional_per_lot=100000,margin_per_lot=1000,atr_fraction=.001,spread_fraction=.0001,
              minimum_lot=.01,maximum_lot=100,lot_step=.01);base.update(overrides);return base

def test_capacity_not_rigid_and_volatility_reduces_lots():
    calm=autolot_preview(**args())
    volatile=autolot_preview(**args(atr_fraction=.01))
    assert calm["stress_implied_gross_leverage_cap"]>1 and calm["maximum_diagnostic_lot"]>volatile["maximum_diagnostic_lot"]
    assert calm["commissioning_lot"]>0 and calm["strategy_execution_lot"]==0 and not calm["execution_authorized"]

def test_existing_stress_or_margin_blocks_no_round_up():
    for overrides in (dict(existing_stress_loss=1500),dict(used_margin=26000),dict(free_margin=49000),
                      dict(stop_loss_per_lot=1000000)):
        v=autolot_preview(**args(**overrides))
        assert v["commissioning_lot"]==0
    with pytest.raises(ValueError):adverse_fraction(float("nan"),.001)

def test_loss_and_drawdown_throttle_never_increase_size():
    calm=autolot_preview(**args(daily_start_equity=100000,peak_equity=100000))
    loss=autolot_preview(**args(daily_start_equity=101000,peak_equity=101000))
    assert loss["maximum_diagnostic_lot"]<=calm["maximum_diagnostic_lot"]
    assert loss["strategy_execution_lot"]==0

def test_zero_edge_has_zero_capacity_when_supplied():
    assert autolot_preview(**args(validated_fractional_kelly_risk=0))["maximum_diagnostic_lot"]==0

def test_adaptive_shadow_reuses_independent_gate():
    now=datetime.now(timezone.utc)
    s=Snapshot("sim",now,100000,100000,100000,500,450000,98000,True,False)
    p=Proposal("sim","buy",1.1,1.099,0.1,100000,1.,0.,100)
    preview=autolot_preview(**args())
    assert adaptive_shadow_gate(p,s,preview=preview,now=now)==()
    assert adaptive_shadow_gate(p,s,preview=None,now=now)==("adaptive_evidence_unavailable",)

@pytest.fixture
def env(tmp_path):
    common=tmp_path/"Common"/"Files";common.mkdir(parents=True);data=tmp_path/"terminal"
    (data/"MQL5"/"Scripts").mkdir(parents=True);return common,data

def start(env):
    return prepare(*env,server="MetaQuotes-Demo",login="1234",symbol="XAUUSD",side="buy",now=1700000000)["challenge"]

def write(env,n,status="check_passed",nums=None,ints=None):
    ints=ints or [1,0,1,1,1,0,0,1,2,0]
    # existing notional 450k, candidate 10000, rate .004 => 40 stress, cap (450000+600/.004)/100000=6
    nums=nums or [100000,500,20,520,450000,4.6,.1,3600,3600.2,3599,3603,30,97970,99999,900,40,.004,6,.2,2000,98000,1500]
    data=[VERSION,n,"MetaQuotes-Demo","1234","XAUUSD","buy","1700000005","demo",status,
          "|".join(map(str,ints)),"|".join(map(str,nums)),"END"]
    (env[0]/f"ICTSMC_native_adaptive_{n}.reply").write_text("\n".join(data)+"\n",encoding="ascii")

def test_actual_adaptive_receipt_permits_over_one_x_diagnostic(env):
    n=start(env);write(env,n)
    r=verify(env[0],n,now=1700000010)
    assert r["broker_check_passed"] and r["projected_gross_leverage"]==4.6
    assert r["adaptive_stress_implied_gross_leverage_cap"]==6 and r["strategy_execution_lot"]==0
    assert not r["order_authority"]

def test_inconsistent_dynamic_cap_rejected(env):
    n=start(env)
    nums=[100000,500,20,520,450000,4.6,.1,3600,3600.2,3599,3603,30,97970,99999,900,40,.004,20,.2,2000,98000,1500]
    write(env,n,nums=nums)
    with pytest.raises(ValueError):verify(env[0],n,now=1700000010)

def test_existing_stress_budget_blocks_without_call(env):
    n=start(env)
    nums=[100000,500,-1,-1,600000,6,-1,-1,-1,-1,-1,-1,-1,-1,1501,-1,-1,-1,-1,2000,98000,1500]
    write(env,n,status="blocked_existing_stress_budget",nums=nums,ints=[1,0,0,0,0,-1,-1,-1,-1,-1])
    r=verify(env[0],n,now=1700000010);assert not r["check_called"] and r["existing_volatility_stress_loss"]==1501

def test_generated_native_adaptive_has_no_rigid_ceiling_or_order_send():
    s=script_bytes().decode()
    assert "CopyRates(symbol,PERIOD_H1,1,15,rates)" in s and "request.volume=e.lots" in s
    assert "GROSS_LEVERAGE" not in s and "e.projected_leverage>1" not in s and "OrderSend(" not in s
    assert "__STRESS_FLOOR__" not in s and "OrderCheck(request,result)" in s


def test_reference_volatility_scale_cannot_widen_existing_sample_ceiling():
    from ict_smc_quant.adaptive_exposure import reference_volatility_scale
    r=reference_volatility_scale(target=.005,sample=.01,alternatives=(.003,.004))
    assert r["sample_only_scale"]==.5 and r["down_only_scale"]==.5
    r=reference_volatility_scale(target=.005,sample=.01,alternatives=(.02,.004))
    assert r["down_only_scale"]==.25 and r["execution_authorized"] is False
    r=reference_volatility_scale(target=.005,sample=0.,alternatives=(.02,))
    assert r["sample_only_scale"] is None and r["down_only_scale"]==0.
    with pytest.raises(ValueError):reference_volatility_scale(target=.005,sample=.01,alternatives=(float("nan"),))
