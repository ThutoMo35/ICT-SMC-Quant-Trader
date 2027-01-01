"""Standalone research diagnostics: no broker or governor authorization."""
import json
import math
import sys

import pytest

from ict_smc_quant.capital_preservation import capital_review, expected_shortfall
from ict_smc_quant.risk_advanced import fractional_kelly, historical_tail_risk


def review(**overrides):
    inputs = dict(probability_lower=.6, win_r=2., loss_r=1., risk_cap=.02,
                  kelly_fraction=.25, stress_loss_r=3., stress_budget=.09,
                  gross_leverage=1.5, leverage_cap=2.)
    return capital_review(**(inputs | overrides))


@pytest.mark.parametrize("changes, ceiling", [
    ({}, .02),
    ({"risk_cap": .20, "stress_budget": .09}, .03),
    ({"risk_cap": .20, "stress_budget": .60, "kelly_fraction": .10}, .04),
    ({"gross_leverage": 2.}, .02),
    ({"gross_leverage": 2.000001}, 0.),
    ({"probability_lower": .2}, 0.),
    ({"probability_lower": 0.}, 0.),
    ({"probability_lower": 1.}, .02),
    ({"kelly_fraction": 0.}, 0.),
])
def test_risk_ceilings_remain_diagnostic(changes, ceiling):
    result = review(**changes)
    assert result["risk_fraction_ceiling"] == pytest.approx(ceiling)
    assert result["status"] == ("shadow_review" if ceiling else "abstain")
    assert result["execution_authorized"] is False
    json.dumps(result, allow_nan=False)


def test_reconciles_existing_kelly_with_nonunit_loss():
    # Existing production analytics expresses Kelly in loss units;
    # this offline diagnostic expresses it in units of proposed risk.
    p, w, loss = .65, 2.4, 1.7
    reference = fractional_kelly(p, w, loss).raw_kelly_fraction / loss
    result = review(probability_lower=p, win_r=w, loss_r=loss)
    assert result["kelly_fraction_full"] == pytest.approx(reference)


@pytest.mark.parametrize("key,value", [
    ("probability_lower", float("nan")), ("win_r", float("inf")),
    ("loss_r", -float("inf")), ("risk_cap", True),
    ("kelly_fraction", "0.2"), ("stress_loss_r", None),
    ("stress_budget", 10**1000), ("gross_leverage", complex(1,2)),
    ("leverage_cap", False),
    ("probability_lower", -0.1), ("probability_lower", 1.1),
    ("win_r", 0.), ("loss_r", 0.), ("risk_cap", 0.), ("risk_cap", 1.1),
    ("kelly_fraction", -.1), ("kelly_fraction", 1.1),
    ("stress_loss_r", .5), ("stress_budget", 0.), ("stress_budget", 1.1),
    ("gross_leverage", -.1), ("leverage_cap", 0.),
])
def test_invalid_inputs_are_rejected_not_scored(key, value):
    with pytest.raises(ValueError):
        review(**{key: value})


def test_positive_kelly_overflow_rejected_and_negative_edge_abstains():
    tiny = math.nextafter(0., 1.)
    with pytest.raises(ValueError, match="unrepresentable"):
        review(loss_r=tiny, stress_loss_r=tiny)
    # Equal extreme payoffs are a finite, zero-edge result, not NaN.
    result = review(probability_lower=.5, win_r=tiny, loss_r=tiny, stress_loss_r=tiny)
    assert result == {"risk_fraction_ceiling":0., "kelly_fraction_full":0.,
                      "status":"abstain", "execution_authorized":False}
    assert review(probability_lower=0., win_r=tiny)["risk_fraction_ceiling"] == 0.


def test_tail_mass_boundary_and_fractional_observation():
    assert expected_shortfall(range(10), .9) == 9
    assert expected_shortfall(range(20), .95) == 19
    assert expected_shortfall([10, 6, 1, 0, -5], .7) == pytest.approx(13/1.5)
    with pytest.raises(ValueError, match="insufficient"):
        expected_shortfall(range(10), math.nextafter(.9, 1.))


def test_tail_finite_on_large_losses_and_signed_gains():
    maximum = sys.float_info.max
    assert expected_shortfall([maximum, maximum, 0., 0.], .5) == maximum
    assert expected_shortfall([-3., -1., -2., -4.], .5) == -1.5
    assert expected_shortfall([maximum, -maximum], .25) == pytest.approx(maximum/3)


def test_tail_matches_canonical_return_analytics_in_shared_domain():
    losses = [.01, .03, -.04, .015, -.02, .05, .04, .02, -.03, .01]
    assert expected_shortfall(iter(losses), .75) == pytest.approx(
        historical_tail_risk([-x for x in losses], .75).expected_shortfall)


@pytest.mark.parametrize("losses, confidence", [
    ([], .5), ([float("nan")], .5), ([float("inf")], .5),
    ([True, False], .5), (["1", "2"], .5), ([10**1000], .5),
    (None, .5), ([1, 2], True), ([1, 2], float("nan")),
    ([1, 2], 0.), ([1, 2], 1.), ([1, 2], "0.5"),
    ([1, 2], .99),
])
def test_invalid_tail_inputs_fail_closed(losses, confidence):
    with pytest.raises(ValueError):
        expected_shortfall(losses, confidence)
