import pytest
from ict_smc_quant.signal_metrics import (
    information_coefficient, ic_stability, fundamental_law,
    signal_half_life, turnover, quantile_spread)

def test_ic():
    assert information_coefficient([1,2,3],[2,4,8])==pytest.approx(1)
    assert information_coefficient([1,2,3],[8,4,2])==pytest.approx(-1)
    assert information_coefficient([1,1,1],[1,2,3]) is None
    with pytest.raises(ValueError):
        information_coefficient([1,2,3],[1,2])

def test_stability():
    assert ic_stability([.1,.2,.3])==pytest.approx(2)
    assert ic_stability([.1,.1]) is None

def test_law():
    assert fundamental_law(.05,400)==pytest.approx(1)

def test_decay():
    assert signal_half_life([(0,.08),(5,.04),(10,.02)])==pytest.approx(5)
    assert signal_half_life([(0,.08),(5,-.04),(10,.02)]) is None

def test_turnover():
    result=turnover({"A":.6,"B":.4},{"A":.4,"B":.6},10)
    assert result["one_way_turnover"]==pytest.approx(.2)
    assert result["cost_fraction"]==pytest.approx(.0004)

def test_quantiles():
    result=quantile_spread(range(10),range(10))
    assert result["spread"]==8
    assert result["monotonic"]
    assert not result["execution_authorized"]
    assert quantile_spread([1]*10,range(10)) is None
