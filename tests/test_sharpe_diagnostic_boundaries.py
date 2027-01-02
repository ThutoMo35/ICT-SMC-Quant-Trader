"""PSR/DSR and MinTRL numeric and statistical input contracts."""
from math import erfc, isfinite, sqrt
from statistics import NormalDist
import pytest
from ict_smc_quant.validation import (
    probabilistic_sharpe_ratio as psr, deflated_sharpe_ratio as dsr,
    expected_max_sharpe as hurdle, minimum_track_record_length as mintrl,
)


@pytest.mark.parametrize("value", [True, False, "0.1", complex(.1, 0), 10**400,
                                   float("inf"), float("nan")])
@pytest.mark.parametrize("call", [
    lambda x: psr(x, 30),
    lambda x: psr(.1, 30, benchmark=x),
    lambda x: psr(.1, 30, skew=x),
    lambda x: psr(.1, 30, kurtosis=x),
    lambda x: dsr(.1, 30, 5, trial_sharpe_std=x),
    lambda x: hurdle(1, .1, null_mean=x),
    lambda x: mintrl(x),
    lambda x: mintrl(.1, confidence=x),
])
def test_invalid_scalars_raise_value_error(value, call):
    with pytest.raises(ValueError):
        call(value)


@pytest.mark.parametrize("call", [
    lambda: psr(.01, 30, skew=2, kurtosis=3),
    lambda: dsr(.01, 30, 5, skew=-2, kurtosis=3),
    lambda: mintrl(.01, skew=2, kurtosis=3),
    lambda: mintrl(-.01, skew=2, kurtosis=3),
    lambda: psr(.1, 30, skew=1e200, kurtosis=1e308),
    lambda: psr(.1, 10**400),
    lambda: dsr(.1, 10**400, 2),
    lambda: hurdle(100, 1e308),
    lambda: mintrl(1e-300),
])
def test_impossible_moments_or_unrepresentable_result(call):
    with pytest.raises(ValueError):
        call()


def test_large_valid_sharpe_does_not_create_overflow_or_false_probability():
    expected = NormalDist().cdf(sqrt(2))
    assert psr(1e200, 2) == pytest.approx(expected)
    assert psr(-1e200, 2) == pytest.approx(1-expected)
    assert dsr(1e200, 2, 1) == pytest.approx(expected)
    assert mintrl(1e200) == 3


def test_large_finite_moments_do_not_turn_variance_into_infinity():
    assert psr(1e100, 10**200, kurtosis=1e200) == pytest.approx(NormalDist().cdf(2))
    # Unrepresentable intermediate, finite mathematically valid final benchmark.
    v = hurdle(20, 1e308, null_mean=-1e308)
    assert isfinite(v)
    assert v / 1e308 == pytest.approx(hurdle(20, 1)-1)


def test_near_degenerate_valid_variance_not_lost_to_cancellation():
    # Two-point distribution with skew 2 and non-excess kurtosis 5:
    # variance factor = (1-SR)^2, nonzero even close to SR=1.
    s = 1 + 2**-30
    assert psr(s, 2, benchmark=1, skew=2, kurtosis=5) == pytest.approx(NormalDist().cdf(1))
    assert mintrl(s, 1, skew=2, kurtosis=5) == 4
    with pytest.raises(ValueError):
        psr(1, 2, skew=2, kurtosis=5)


def test_negative_tail_retains_representable_probability():
    # At n=101 with symmetric two-point returns, z=-10.
    assert psr(-1, 101, kurtosis=1) == pytest.approx(.5*erfc(10/sqrt(2)), rel=1e-12, abs=0)


@pytest.mark.parametrize("s,n,b,g,k", [
    (.1,252,0,0,3), (.3,100,.1,-.5,4), (-.2,50,0,.4,3),
    (.4,50,.4,0,1), (.1,30,0,.3,1.09),
])
def test_published_equation_ordinary_inputs(s,n,b,g,k):
    expected = NormalDist().cdf((s-b)*sqrt(n-1)/sqrt(1-g*s+(k-1)*s*s/4))
    assert psr(s,n,b,g,k) == pytest.approx(expected)
    assert dsr(s,n,1,g,k) == pytest.approx(psr(s,n,0,g,k))
    if s > b:
        assert psr(s, mintrl(s,b,g,k), b,g,k) >= .95
    else:
        assert mintrl(s,b,g,k) is None
