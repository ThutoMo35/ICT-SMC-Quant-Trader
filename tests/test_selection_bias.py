from math import sqrt
import pytest
from ict_smc_quant.validation import (probabilistic_sharpe_ratio,deflated_sharpe_ratio,
    expected_max_sharpe,minimum_track_record_length,cscv_overfitting,selection_bias_report)


def test_published_dsr_uses_nonannualized_dispersion_and_more_trials_raise_hurdle():
    assert expected_max_sharpe(1,.2)==0
    assert expected_max_sharpe(20,.05)>expected_max_sharpe(2,.05)>0
    assert deflated_sharpe_ratio(.1,252,1)==pytest.approx(probabilistic_sharpe_ratio(.1,252))
    assert deflated_sharpe_ratio(.1,252,20,trial_sharpe_std=.05)<probabilistic_sharpe_ratio(.1,252)
    assert expected_max_sharpe(20,.1)==pytest.approx(2*expected_max_sharpe(20,.05))
    assert minimum_track_record_length(-.1)==None
    assert minimum_track_record_length(.2,0)>2
    with pytest.raises(ValueError):expected_max_sharpe(0,.1)


def test_cscv_equal_blocks_ranking_and_explicit_undefined():
    a=[.01,.02,-.005,.015]*16
    b=[-.02,-.01,.003,-.005]*16
    p=cscv_overfitting({"a":a,"b":b},blocks=8)
    assert p["valid_partitions"]==70 and p["invalid_partitions"]==0
    assert p["probability_of_backtest_overfitting"]==0
    assert p["selected_negative_oos_sharpe_fraction"]==0
    z=cscv_overfitting({"a":a,"zero":[0]*len(a)},blocks=8)
    assert z["probability_of_backtest_overfitting"] is None
    assert selection_bias_report({"a":a,"copy":a})["reason"]=="duplicate_trial_paths"
    assert not selection_bias_report({"a":a,"b":b})["execution_authorized"]


def test_cscv_reject_unequal_and_nonfinite_paths():
    with pytest.raises(ValueError):cscv_overfitting({"a":[.1]*32,"b":[.1]*31})
    with pytest.raises(ValueError):cscv_overfitting({"a":[.1]*32,"b":[float("nan")]*32})


def test_covariance_stress_duplicate_paths_do_not_create_diversification():
    from statistics import stdev
    a=[.01,-.01,.02,-.02]*8
    r=selection_bias_report({"a":a,"b":a})
    assert r["reason"]=="duplicate_trial_paths"
    stress=r["covariance_stress"]
    assert stress["sample_daily_volatility"]==pytest.approx(stdev(a))
    assert stress["perfect_positive_comovement_volatility"]==pytest.approx(stdev(a))
    assert stress["halfway_comovement_stress_volatility"]==pytest.approx(stdev(a))
    assert stress["diagonal_volatility"]==pytest.approx(stdev(a)/sqrt(2))
    assert stress["execution_authorized"] is False


def test_covariance_stress_opposite_paths_reveal_fragile_hedge():
    from statistics import stdev
    a=[.01,-.01,.02,-.02]*8
    r=selection_bias_report({"long":a,"inverse":[-v for v in a]})["covariance_stress"]
    assert r["sample_daily_volatility"]==pytest.approx(0)
    assert r["diagonal_shrink_25pct_volatility"]==pytest.approx(stdev(a)/sqrt(8))
    assert r["halfway_comovement_stress_volatility"]==pytest.approx(stdev(a)/sqrt(2))
    assert r["perfect_positive_comovement_volatility"]==pytest.approx(stdev(a))
    assert r["empirical_equal_weight_expected_shortfall_95"]==0
    assert r["promotion_allowed"] is False


def test_covariance_stress_orthogonal_paths_and_tail_mass():
    from statistics import stdev
    import json
    a=[.02,.02,-.02,-.02]*8
    b=[.01,-.01,.01,-.01]*8
    stress=selection_bias_report({"a":a,"b":b})["covariance_stress"]
    independent=sqrt(stdev(a)**2+stdev(b)**2)/2
    assert stress["sample_daily_volatility"]==pytest.approx(independent)
    assert stress["diagonal_shrink_25pct_volatility"]==pytest.approx(independent)
    assert stress["perfect_positive_comovement_volatility"]==pytest.approx((stdev(a)+stdev(b))/2)
    assert stress["empirical_equal_weight_expected_shortfall_95"]==pytest.approx(.015)
    assert stress["empirical_tail_observation_mass"]==pytest.approx(1.6)
    assert stress["basis"]=="equal-weight daily closed-return proxy, not account NAV"
    json.dumps(stress,allow_nan=False)


def test_covariance_stress_insufficient_and_constant_paths():
    r=selection_bias_report({"a":[.01]*29,"b":[0.]*29})["covariance_stress"]
    assert r["status"]=="insufficient_observations"
    assert r["sample_daily_volatility"] is None
    r=selection_bias_report({"a":[.01]*32,"b":[0.]*32})["covariance_stress"]
    assert r["status"]=="all_paths_constant"
    assert r["sample_daily_volatility"] is None
    r=selection_bias_report({"a":[.01,-.01]*16,"b":[0.]*32})["covariance_stress"]
    assert r["status"]=="computed_with_constant_paths"
    assert r["constant_paths"]==["b"]


def test_selection_rejects_boolean_and_non_numeric_series():
    for value in (True,".01",complex(1,0),10**400,float("inf")):
        with pytest.raises(ValueError):
            selection_bias_report({"a":[.01]*32,"b":[value]*32})


def test_covariance_stress_bounds_do_not_downsample_or_select_subset():
    for paths in ({"a":[0.]*5001,"b":[0.]*5001},
                  {str(i):[0.]*32 for i in range(129)}):
        r=selection_bias_report(paths)["covariance_stress"]
        assert r["status"]=="above_diagnostic_sample_limit"
        assert r["paths"]==len(paths)
        assert r["observations"]==len(next(iter(paths.values())))
        assert r["sample_daily_volatility"] is None
