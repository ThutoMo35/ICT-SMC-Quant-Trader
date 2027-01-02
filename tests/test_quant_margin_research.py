"""Common-currency, offline calculations only; no venue margin authority."""
import json
import math
import sys

import pytest

from ict_smc_quant.quant_margin_research import (
    covered_forward, ewma_variance, linear_stress, margin_snapshot,
    parkinson_variance, pip_value, positive, recovery_gain, risk_notional,
)

MAX = sys.float_info.max
TINY = math.nextafter(0., 1.)


def test_account_snapshot_independent_arithmetic():
    r = margin_snapshot(10_000, 25_000, 2_000, 800, reserved=500)
    assert r == {"effective_leverage":2.5, "free_margin":7500.,
                 "utilization":.25, "margin_level_pct":500.,
                 "excess_liquidity":9200., "execution_authorized":False}
    flat = margin_snapshot(100,0,0,0)
    assert flat["margin_level_pct"] is None
    assert flat["free_margin"] == 100
    assert flat["execution_authorized"] is False
    deficit = margin_snapshot(100,500,120,110,10)
    assert deficit["free_margin"] == -30
    assert deficit["excess_liquidity"] == -10
    assert deficit["utilization"] == pytest.approx(1.3)


def test_margin_intermediate_overflow_does_not_fake_results():
    r = margin_snapshot(MAX, MAX, MAX, MAX, reserved=MAX)
    assert r["effective_leverage"] == 1.
    assert r["free_margin"] == -MAX
    assert r["utilization"] == 2.
    assert r["margin_level_pct"] == 100.
    assert r["excess_liquidity"] == 0.
    json.dumps(r, allow_nan=False)
    with pytest.raises(ValueError, match="unrepresentable"):
        margin_snapshot(TINY, MAX, 0, 0)
    with pytest.raises(ValueError, match="unrepresentable"):
        margin_snapshot(MAX, 0, TINY, 0)


def test_risk_notional_and_pip_value_formula():
    assert risk_notional(10000, .01, .02, .005) == pytest.approx(4000)
    assert pip_value(100_000,.0001,1.) == pytest.approx(10)
    assert pip_value(100_000,.01,.0067) == pytest.approx(6.7)
    assert risk_notional(MAX, 1, MAX, MAX) == .5
    assert pip_value(MAX, MAX, TINY) == pytest.approx(float(MAX*TINY)*MAX)
    with pytest.raises(ValueError, match="unrepresentable"):
        risk_notional(MAX,1,TINY,0)
    with pytest.raises(ValueError, match="unrepresentable"):
        pip_value(MAX,2,1)
    with pytest.raises(ValueError, match="unrepresentable"):
        pip_value(TINY,.5,1)


def test_linear_stress_offsetting_long_short_and_maintenance():
    r = linear_stress(1000,[400,-200],[-.25,.5],700,extra_cost=100)
    assert r["stressed_equity"] == pytest.approx(700)
    assert r["maintenance_surplus"] == pytest.approx(0,abs=1e-12)
    assert r["maintenance_breach"] is True
    assert r["execution_authorized"] is False
    flat = linear_stress(100,[],[],0)
    assert flat == {"stressed_equity":100.,"maintenance_surplus":100.,
                    "maintenance_breach":False,"execution_authorized":False}
    # Opposing huge PnL terms are individually beyond float range.
    assert linear_stress(100,[MAX,-MAX],[2,2],0)["stressed_equity"] == 100
    assert linear_stress(100,[100],[-1],0)["maintenance_breach"] is True
    assert linear_stress(100,[-100],[2],10)["maintenance_surplus"] == -110
    with pytest.raises(ValueError, match="unrepresentable"):
        linear_stress(MAX,[MAX],[2],0)


def test_covered_forward_formula_and_large_compensating_factors():
    assert covered_forward(1.2,.02,.05,1.) == pytest.approx(1.2*1.05/1.02)
    assert covered_forward(1.2,-.01,.02,0.) == 1.2
    assert covered_forward(MAX,1,1,1) == MAX
    assert covered_forward(2,MAX,MAX,2) == 2
    with pytest.raises(ValueError, match="unrepresentable"):
        covered_forward(MAX,0,1,1)
    with pytest.raises(ValueError, match="unrepresentable"):
        covered_forward(TINY,1,0,1)


def test_parkinson_uses_finite_log_range_even_if_price_ratio_overflows():
    assert parkinson_variance([2.,3.],[1.,3.]) == pytest.approx(math.log(2)**2/(8*math.log(2)))
    assert parkinson_variance([1,2],[1,2]) == 0.
    assert parkinson_variance([MAX],[TINY]) == pytest.approx((math.log(MAX)-math.log(TINY))**2/(4*math.log(2)))
    close = math.nextafter(1.,2.)
    assert parkinson_variance([close],[1.]) == pytest.approx(math.log1p(close-1)**2/(4*math.log(2)),rel=1e-12,abs=0)


def test_ewma_and_recovery_reporting():
    assert ewma_variance(.04,-.1,.9) == pytest.approx(.037)
    assert ewma_variance(0.,0.) == 0.
    # Squaring overflows before applying extremely small (1-decay).
    ret = math.sqrt(MAX)*2
    decay = math.nextafter(1.,0.)
    assert ewma_variance(0,ret,decay) == pytest.approx((ret*math.sqrt(1-decay))**2)
    with pytest.raises(ValueError, match="unrepresentable"):
        ewma_variance(0,MAX,.5)
    assert recovery_gain(.25) == pytest.approx(1/3)
    assert recovery_gain(0.) == 0.
    assert recovery_gain(.5) == 1.


@pytest.mark.parametrize("call,args", [
    (positive,(True,)), (positive,(0,)), (positive,(float("nan"),)),
    (positive,("1",)), (positive,(10**1000,)),
    (margin_snapshot,(0,0,0,0)), (margin_snapshot,(100,-1,0,0)),
    (margin_snapshot,(100,1,-1,0)), (margin_snapshot,(100,1,0,-1)),
    (margin_snapshot,(100,1,0,0,-1)), (margin_snapshot,(100,1,0,False)),
    (margin_snapshot,(100,1,"0",0)), (margin_snapshot,(100,1,0,float("inf"))),
    (risk_notional,(100,1.1,.01,0)), (risk_notional,(100,0,.01,0)),
    (risk_notional,(100,.01,0,0)), (risk_notional,(100,.01,.01,-.01)),
    (risk_notional,(100,.01,.01,None)),
    (linear_stress,(100,[1],[],0)), (linear_stress,(100,[1],[-1.01],0)),
    (linear_stress,(100,[1],[0],-1)), (linear_stress,(100,[1],[0],0,-1)),
    (linear_stress,(100,None,[0],0)), (linear_stress,(100,[True],[0],0)),
    (linear_stress,(100,[1],[float("inf")],0)),
    (pip_value,(0,1,1)), (pip_value,(1,-1,1)), (pip_value,(1,1,False)),
    (covered_forward,(0,0,0,1)), (covered_forward,(1,0,0,-1)),
    (covered_forward,(1,-1,0,1)), (covered_forward,(1,0,-1,1)),
    (covered_forward,(1,float("nan"),0,1)),
    (parkinson_variance,([],[])), (parkinson_variance,([1],[])),
    (parkinson_variance,([1],[2])), (parkinson_variance,([1],[0])),
    (parkinson_variance,([1],None)), (parkinson_variance,([True],[1])),
    (ewma_variance,(-1,0,.5)), (ewma_variance,(0,0,0)),
    (ewma_variance,(0,0,1)), (ewma_variance,(0,0,True)),
    (ewma_variance,(0,float("inf"),.5)),
    (recovery_gain,(-.1,)), (recovery_gain,(1.,)), (recovery_gain,(True,)),
    (recovery_gain,("0.4",)), (recovery_gain,(float("nan"),)),
])
def test_invalid_input_is_rejected(call,args):
    with pytest.raises(ValueError):
        call(*args)
