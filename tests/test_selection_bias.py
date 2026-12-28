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
