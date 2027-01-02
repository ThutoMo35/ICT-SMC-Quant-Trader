"""Independent rational log-wealth oracle for closed-trade drawdown."""
from fractions import Fraction
from math import ceil, expm1, log1p
from random import Random

import pytest

from ict_smc_quant.drawdown_stress import (
    conditional_drawdown_at_risk, trade_sequence_stress,
)


def oracle(values, unit):
    logs = [log1p(v) if unit == "simple_fraction" else float(v) for v in values]
    wealth = peak = Fraction(0)
    result = []
    for value in logs:
        wealth += Fraction.from_float(value)
        peak = max(wealth, peak)
        result.append(-expm1(float(wealth - peak)))
    return result


@pytest.mark.parametrize(("values", "unit"), [
    ([700., -1e-20] + [0.] * 18, "log_return"),
    ([700., -5e-324] + [0.] * 18, "log_return"),
    ([1e200, -1e-20] + [0.] * 18, "simple_fraction"),
    ([-700., -1e-20, 700.] + [0.] * 17, "log_return"),
    ([700., -700., 700., -1e-20] + [0.] * 16, "log_return"),
    ([700., -1e-20, 2e-20, -3e-20] + [0.] * 16, "log_return"),
    ([.01] * 20, "simple_fraction"),
    ([-.01] * 20, "simple_fraction"),
    ([0.] * 20, "log_return"),
])
def test_cdar_exact_log_wealth_reference(values, unit):
    actual = conditional_drawdown_at_risk(values, return_unit=unit, confidence=.9)
    expected = sorted(oracle(values, unit), reverse=True)
    assert actual.max_drawdown == expected[0]
    assert actual.drawdown_at_risk == expected[-ceil(.9 * len(values))]
    assert actual.conditional_drawdown_at_risk == sum(expected[:2]) / 2
    assert actual.execution_authorized is False


@pytest.mark.parametrize(("values", "unit"), [
    ([700., -1e-20, -2e-20, 1e-20] + [0.] * 26, "log_return"),
    ([1e200, -1e-20, -2e-20, 1e-20] + [0.] * 26, "simple_fraction"),
    ([.03, -.02, -.01, .04, -.03] * 6, "simple_fraction"),
])
def test_both_seeded_stress_distributions_against_rational_oracle(values, unit):
    seed = 17
    n = len(values)
    reps = 1000
    block_size = 5
    rng = Random(seed)
    block_rng = Random(seed ^ 0x9E3779B9)
    actual = trade_sequence_stress(
        values, return_unit=unit, seed=seed, replications=reps, block_size=block_size
    )
    perm = []
    boots = []
    for _ in range(reps):
        p = values.copy()
        rng.shuffle(p)
        perm.append(max(oracle(p, unit)))
        b = []
        while len(b) < n:
            start = block_rng.randrange(n-block_size+1)
            b.extend(values[start:start+min(block_size, n-len(b))])
        boots.append(max(oracle(b, unit)))
    assert actual["observed_max_drawdown"] == max(oracle(values, unit))
    for key, paths in (("trade_permutation", perm), ("moving_block_bootstrap", boots)):
        paths.sort()
        for percentile in (50, 95, 99):
            assert actual[key][f"p{percentile}_max_drawdown"] == paths[ceil(percentile/100*reps)-1]
        assert actual[key]["worst_max_drawdown"] == paths[-1]
        assert actual[key]["mean_max_drawdown"] == sum(paths)/reps
    assert actual["execution_authorized"] is False


@pytest.mark.parametrize("unit", ["simple_fraction", "log_return"])
@pytest.mark.parametrize("bad", [10**1000, -(10**1000), Fraction(10**1000, 3), float("inf"), True])
def test_unrepresentable_or_invalid_return_is_controlled(unit, bad):
    with pytest.raises(ValueError):
        conditional_drawdown_at_risk([0.] * 19 + [bad], return_unit=unit)
    with pytest.raises(ValueError):
        trade_sequence_stress([0.] * 29 + [bad], return_unit=unit, replications=1000)


@pytest.mark.parametrize("confidence", [10**1000, Fraction(10**1000, 3), True, float("nan")])
def test_unrepresentable_confidence_is_controlled(confidence):
    with pytest.raises(ValueError):
        conditional_drawdown_at_risk([0.] * 20, return_unit="log_return", confidence=confidence)
