"""Aligned-return selection diagnostics must not depend on monetary scale."""
import json
from math import ldexp, sqrt, ulp
from datetime import date, datetime, timedelta, timezone

import pytest

from ict_smc_quant.validation import cscv_overfitting, selection_bias_report
from ict_smc_quant.paper_attribution import digest
from ict_smc_quant.trial_family import make_plan, make_receipt, review_family


@pytest.mark.parametrize("pattern", [
    (1., 2.), (0., 1.), (1., 1., 1., 2.), (-2., 1., 1., 2.),
    (1., 2., 3., 4.),
])
@pytest.mark.parametrize("exponent", [-1074, -1070, -1022, -500, -20])
def test_sharpe_selection_scale_invariance(pattern, exponent):
    base = list(pattern) * (32 // len(pattern))
    # Use an ordinary lower-ranked comparator, so the first strategy wins.
    other = [-.02, -.01, .001, -.003]*8
    scaled = [ldexp(v, exponent) for v in base]
    # Baseline uses a power-of-two rescaling to keep all simple returns > -1.
    ref = selection_bias_report({"a": [v/8 for v in base], "b": other})
    report = selection_bias_report({"a": scaled, "b": other})
    assert report["raw_trial_count"] == 2
    assert report["winner"] == ref["winner"] == "a"
    for key in ("period_sharpes",):
        assert report[key] == pytest.approx(ref[key])
    for key in ("winner_skew", "winner_nonexcess_kurtosis",
                "psr_vs_zero", "deflated_sharpe_probability"):
        assert report[key] == pytest.approx(ref[key], abs=1e-13)
    assert report["cscv"] == ref["cscv"]
    assert report["promotion_allowed"] is False
    json.dumps(report, allow_nan=False)


@pytest.mark.parametrize("sign", [1., -1.])
@pytest.mark.parametrize("pattern,skew,kurtosis", [
    ([0, 1], 0., 1.),
    ([0, 0, 0, 1], 2/sqrt(3), 7/3),
])
def test_near_constant_winner_uses_centered_offsets(sign, pattern, skew, kurtosis):
    # Positive winner close to 1, with variations of one ULP. For negative
    # sign use a positive affine shift whose variation direction is reversed.
    values = [1. + sign * p * ulp(1.) for p in pattern] * (32//len(pattern))
    report = selection_bias_report({"a": values, "b": [-.02, .01]*16})
    assert report["winner"] == "a"
    assert report["winner_skew"] == pytest.approx(sign*skew, abs=1e-13)
    assert report["winner_nonexcess_kurtosis"] == pytest.approx(kurtosis)
    assert report["promotion_allowed"] is False
    json.dumps(report, allow_nan=False)


def test_cscv_retains_nonconstant_subnormal_path_and_correct_rank():
    ref = {"a": [.125, .25]*16, "b": [.001, .0025]*16}
    tiny = {"a": [ulp(0.), 2*ulp(0.)]*16, "b": ref["b"]}
    assert cscv_overfitting(tiny) == cscv_overfitting(ref)
    constant = cscv_overfitting({"a": [ulp(0.)]*32, "b": ref["b"]})
    assert constant["valid_partitions"] == 0
    assert constant["probability_of_backtest_overfitting"] is None


def test_subnormal_covariance_not_mislabeled_constant():
    tiny = ulp(0.)
    report = selection_bias_report({"a": [tiny, 0.]*16, "b": [0.]*32})
    assert report["reason"] == "constant_trial"
    assert report["covariance_stress"]["constant_paths"] == ["b"]
    # A varying path has dispersion below binary64 representability;
    # no computed covariance/volatility values may imply zero risk.
    assert report["covariance_stress"]["status"] == "unqualified_numeric"
    assert report["covariance_stress"]["sample_daily_volatility"] is None


@pytest.mark.parametrize("exponent", [-1074, -1022, -20])
def test_complete_family_keeps_all_attempts_and_serializes(exponent):
    timestamp = datetime(2026, 12, 30, tzinfo=timezone.utc)
    days = [(date(2024, 1, 1)+timedelta(days=i)).isoformat() for i in range(32)]
    p = make_plan(trials={"a": digest("a"), "b": digest("b")}, baseline_id="cash",
                  baseline_config_sha256=digest("cash"), days=days, source_sha256=digest("src"),
                  split_sha256=digest("split"), cost_sha256=digest("cost"),
                  registered_at=timestamp, scope="synthetic numeric diagnostic")
    paths = {"a": [ldexp(v, exponent) for v in [1., 2.]*16],
             "b": [-.01, .001]*16, "cash": [0.]*32}
    receipts = [make_receipt(p, k, observations=dict(zip(days, v)), status="complete",
                            reason=None, evidence_sha256=digest([k,v]),
                            completed_at=timestamp+timedelta(seconds=1)) for k,v in paths.items()]
    report = review_family(p, receipts, as_of=timestamp+timedelta(seconds=2))
    assert report["registered_trial_count"] == report["completed_trial_count"] == 2
    assert report["selection_bias"]["winner"] == "a"
    assert report["selection_bias"]["period_sharpes"]["a"] == pytest.approx(3*sqrt(31/32))
    assert report["promotion_allowed"] is False
    assert report["execution_authorized"] is False
    json.dumps(report, allow_nan=False)


def test_true_constant_subnormal_paths_remain_undefined():
    report = selection_bias_report({"a": [ulp(0.)]*32, "b": [0.]*32})
    assert report["reason"] == "constant_trial"
    assert report["covariance_stress"]["constant_paths"] == ["a", "b"]
    assert report["covariance_stress"]["status"] == "all_paths_constant"
    assert report["covariance_stress"]["sample_daily_volatility"] is None
