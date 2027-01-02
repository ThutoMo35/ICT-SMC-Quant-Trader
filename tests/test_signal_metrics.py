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

def test_model_breadth_matches_equicorrelation_example():
    from math import sqrt
    from ict_smc_quant.signal_metrics import forecast_error_breadth
    # Walsh columns: mutually orthogonal and centred over 128 observations.
    # 100 residual models share exactly 10% variance in a common factor.
    def walsh(row,col):
        return -1.0 if (row & col).bit_count()%2 else 1.0
    errors=[[sqrt(.1)*walsh(i,1)+sqrt(.9)*walsh(i,j)
             for j in range(2,102)] for i in range(128)]
    result=forecast_error_breadth(errors)
    assert result["models"]==100
    assert result["mean_absolute_correlation"]==pytest.approx(.1)
    assert result["effective_error_breadth"]==pytest.approx(100/10.9)
    assert result["independence_established"] is False
    assert result["execution_authorized"] is False
    independent=forecast_error_breadth([[walsh(i,j) for j in range(1,101)] for i in range(128)])
    assert independent["effective_error_breadth"]==pytest.approx(100)

def test_duplicate_and_inverse_errors_do_not_increase_breadth():
    from ict_smc_quant.signal_metrics import forecast_error_breadth
    x=[[float(i),float(i),-float(i)] for i in range(30)]
    assert forecast_error_breadth(x)["effective_error_breadth"]==pytest.approx(1)
    r=forecast_error_breadth([[float(i),0.] for i in range(30)])
    assert r["status"]=="constant_error_stream"
    assert r["effective_error_breadth"] is None
    assert r["unmeasurable_columns"]==[1]
    assert forecast_error_breadth(x[:29])["status"]=="insufficient_aligned_samples"

@pytest.mark.parametrize("rows",[
    [[1.,2.],[1.]],
    [[1.,float("nan")]],
    [[True,2.]],
    [[1.,"2"]],
    [[1e100,2.]],
    [[1.]*129],
    [[1.]]*513,
])
def test_model_breadth_rejects_invalid_or_unbounded_evidence(rows):
    from ict_smc_quant.signal_metrics import forecast_error_breadth
    with pytest.raises(ValueError):
        forecast_error_breadth(rows)
