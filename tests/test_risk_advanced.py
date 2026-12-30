import unittest

from ict_smc_quant.risk_advanced import (
    fractional_kelly, historical_tail_risk, risk_adjusted_metrics,
    var_coverage_backtest, weighted_stress_scenario,
)


class TailRiskTests(unittest.TestCase):
    def test_historical_var_and_expected_shortfall_are_positive_losses(self):
        result = historical_tail_risk([0.02, 0.01, 0.0, -0.01, -0.04], 0.8)
        self.assertEqual(result.observations, 5)
        self.assertGreaterEqual(result.expected_shortfall, result.var_loss)
        self.assertGreaterEqual(result.var_loss, 0)

    def test_rejects_bad_confidence_and_empty_series(self):
        with self.assertRaises(ValueError):
            historical_tail_risk([], 0.95)
        with self.assertRaises(ValueError):
            historical_tail_risk([0.1], 1.0)

    def test_all_profitable_sample_has_defined_zero_tail_risk(self):
        result = historical_tail_risk([0.01, 0.02, 0.03, 0.04], 0.95)
        self.assertEqual(result.var_loss, 0.0)
        self.assertEqual(result.expected_shortfall, 0.0)


class PathMetricsTests(unittest.TestCase):
    def test_drawdown_and_ratios(self):
        result = risk_adjusted_metrics([0.10, -0.20, 0.10, 0.05], periods_per_year=4)
        self.assertAlmostEqual(result.max_drawdown, 0.20)
        # All three observations after the peak remain underwater; no recovery occurs.
        self.assertEqual(result.max_drawdown_duration, 3)
        self.assertGreater(result.ulcer_index, 0)
        self.assertIsNotNone(result.sharpe_ratio)
        self.assertIsNotNone(result.sortino_ratio)

    def test_rejects_total_loss_period(self):
        with self.assertRaises(ValueError):
            risk_adjusted_metrics([-1.0])


class VaRBacktestTests(unittest.TestCase):
    def test_coverage_counts_and_probabilities(self):
        realized = [0.01, -0.01, 0.02, -0.08, 0.01, -0.01, 0.02, -0.07]
        var = [0.05] * len(realized)
        result = var_coverage_backtest(realized, var, 0.95)
        self.assertEqual(result.breaches, 2)
        for p in (result.kupiec_p_value, result.independence_p_value,
                  result.conditional_coverage_p_value):
            self.assertTrue(0 <= p <= 1)

    def test_rejects_misaligned_inputs(self):
        with self.assertRaises(ValueError):
            var_coverage_backtest([0.0], [0.1, 0.2])


class PositionAndStressTests(unittest.TestCase):
    def test_fractional_kelly_is_capped(self):
        result = fractional_kelly(0.6, 2.0, 1.0, fraction=0.5, max_fraction=0.01)
        self.assertAlmostEqual(result.applied_fraction, 0.01)
        self.assertTrue(result.risk_capped)

    def test_negative_edge_allocates_zero(self):
        result = fractional_kelly(0.2, 1.0, 2.0)
        self.assertEqual(result.applied_fraction, 0)

    def test_weighted_stress(self):
        result = weighted_stress_scenario("risk_off", [-0.1, -0.2], [0.6, 0.4])
        self.assertAlmostEqual(result.portfolio_return, -0.14)
        self.assertAlmostEqual(result.loss_fraction, 0.14)

    def test_rejects_overallocated_portfolio(self):
        with self.assertRaises(ValueError):
            weighted_stress_scenario("bad", [-0.1, -0.2], [0.8, 0.4])


if __name__ == "__main__":
    unittest.main()


def test_closed_replay_metrics_use_daily_grid_and_no_live_authority():
    from datetime import datetime, date, timedelta, timezone
    from math import log
    from ict_smc_quant.risk_advanced import closed_replay_metrics
    t=datetime(2026,1,1,tzinfo=timezone.utc)
    events=[(t+timedelta(days=i),log(.99 if i%2 else 1.005)) for i in range(40)]
    r=closed_replay_metrics(events,date(2026,1,1),date(2026,2,9))
    assert r['trades']==40 and r['calendar_days']==40
    assert r['sharpe_ratio']<0 and r['sortino_ratio']<0 and r['calmar_ratio']<0
    assert r['max_closed_trade_drawdown']>0 and r['raw_kelly_fraction']<0
    assert r['quarter_kelly_diagnostic']==0 and r['execution_authorized'] is False


def test_closed_replay_metrics_refuse_short_sample_annualization():
    from datetime import datetime, date, timezone
    from ict_smc_quant.risk_advanced import closed_replay_metrics
    t=datetime(2026,1,1,tzinfo=timezone.utc)
    r=closed_replay_metrics([(t,-.02)],date(2026,1,1),date(2026,1,2))
    assert r['sharpe_ratio'] is None and r['calmar_ratio'] is None and r['sortino_ratio'] is None
    assert r['max_closed_trade_drawdown']>0 and r['quarter_kelly_diagnostic']==0


def test_kelly_rejects_nonfinite_payoffs_and_replay_rejects_bad_dates():
    import pytest
    from datetime import date, datetime, timezone
    from ict_smc_quant.risk_advanced import closed_replay_metrics
    with pytest.raises(ValueError):
        fractional_kelly(.6,float('inf'),1.)
    with pytest.raises(ValueError):
        closed_replay_metrics([(datetime(2026,1,3,tzinfo=timezone.utc),.01)],date(2026,1,1),date(2026,1,2))


def test_strict_path_metrics_reject_invalid_sample_and_annualization():
    import pytest
    for values, kwargs in [
        ([True, .01], {}),
        ([.01], {"periods_per_year": True}),
        ([.01], {"periods_per_year": 2.5}),
        ([.01], {"risk_free_per_period": True}),
        ([.01], {"minimum_acceptable_return": float("nan")}),
        ([1e200, 1e200], {"periods_per_year": 1}),
        ([-.999999999999] * 40, {"periods_per_year": 1}),
        ([100.0], {"periods_per_year": 365}),
    ]:
        with pytest.raises(ValueError):
            risk_adjusted_metrics(values, **kwargs)


def test_closed_replay_explicit_profit_factor_and_cdar_availability():
    from datetime import datetime, date, timedelta, timezone
    from math import log1p
    import json
    import pytest
    from ict_smc_quant.risk_advanced import closed_replay_metrics
    t = datetime(2026, 1, 1, tzinfo=timezone.utc)
    end = date(2026, 1, 30)
    empty = closed_replay_metrics([], t.date(), end)
    assert empty["profit_factor"] is None and empty["profit_factor_status"] == "NO_TRADES"
    assert empty["closed_trade_cdar_95"] is None
    assert empty["closed_trade_cdar_status"] == "insufficient_sample"
    flat = closed_replay_metrics([(t, 0.)], t.date(), end)
    assert flat["profit_factor_status"] == "NO_WINS_OR_LOSSES"
    winners = closed_replay_metrics([(t, .001)], t.date(), end)
    assert winners["profit_factor_status"] == "NO_LOSSES"
    losing = closed_replay_metrics([(t + timedelta(days=i), log1p(-.01)) for i in range(30)], t.date(), end)
    assert losing["profit_factor_status"] == "FINITE" and losing["profit_factor"] == 0.
    # Worst 1.5 trade-closure drawdown samples, fractional weighting.
    expected = ((1 - .99**30) + .5 * (1 - .99**29)) / 1.5
    assert losing["closed_trade_cdar_95"] == pytest.approx(expected)
    assert losing["closed_trade_cdar_status"] == "computed_closed_trade_proxy"
    assert losing["closed_trade_cdar_observations"] == 30
    assert losing["execution_authorized"] is False
    json.dumps(losing, allow_nan=False)


def test_closed_replay_rejects_invalid_log_returns_before_scoring():
    from datetime import datetime, timezone
    import pytest
    from ict_smc_quant.risk_advanced import closed_replay_metrics
    t = datetime(2026, 1, 1, tzinfo=timezone.utc)
    for invalid in [True, "0.01", float("inf"), 1000.0, -1000.0]:
        with pytest.raises(ValueError):
            closed_replay_metrics([(t, invalid)], t.date(), t.date())
    # Same-day accumulation overflow must fail as a validation error.
    with pytest.raises(ValueError):
        closed_replay_metrics([(t, 400.), (t, 400.)], t.date(), t.date())


def test_cdar_does_not_downsample_long_sequence_and_short_extrapolation_is_omitted():
    from datetime import datetime, timezone
    from ict_smc_quant.risk_advanced import closed_replay_metrics
    t = datetime(2026, 1, 1, tzinfo=timezone.utc)
    long = closed_replay_metrics([(t, 0.)] * 5001, t.date(), t.date())
    assert long["closed_trade_cdar_95"] is None
    assert long["closed_trade_cdar_status"] == "above_diagnostic_sample_limit"
    assert long["closed_trade_cdar_observations"] == 5001
    short = closed_replay_metrics([(t, 4.)], t.date(), t.date())
    assert short["compounded_return"] > 50.
    assert short["annualized_return"] is None
    assert short["ratio_status"] == "insufficient_sample"


def test_kelly_ignores_flat_outcomes_in_binary_payoff_diagnostic():
    from datetime import datetime, timedelta, timezone
    from math import log1p
    import pytest
    from ict_smc_quant.risk_advanced import closed_replay_metrics
    t = datetime(2026, 1, 1, tzinfo=timezone.utc)
    # One +2%, one -1%, two flat returns, repeated.
    values = [.02, -.01, 0., 0.] * 10
    outcomes = [(t + timedelta(days=i), log1p(x)) for i, x in enumerate(values)]
    result = closed_replay_metrics(outcomes, t.date(), outcomes[-1][0].date())
    assert result["win_rate"] == .25  # all evaluated closures
    assert result["kelly_nonflat_observations"] == 20
    assert result["kelly_nonflat_win_probability"] == .5
    assert result["raw_kelly_fraction"] == pytest.approx(.25)
    assert result["quarter_kelly_diagnostic"] == 0.  # only 20 nonflat outcomes
    assert result["execution_authorized"] is False
    # 40 nonflat outcomes passes the existing minimum sample threshold.
    more = [(t + timedelta(days=i), log1p(x)) for i, x in enumerate(values * 2)]
    result = closed_replay_metrics(more, t.date(), more[-1][0].date())
    assert result["quarter_kelly_diagnostic"] == .005
    assert result["raw_kelly_fraction"] == pytest.approx(.25)


def test_kelly_rejects_boolean_and_unrepresentable_payoff_ratio():
    import pytest
    for args in [(True, 2., 1.), (.5, True, 1.), (.5, 1e308, 1e-308),
                 (.5, 1e-308, 1e308)]:
        with pytest.raises(ValueError):
            fractional_kelly(*args)


def test_tail_risk_exact_and_fractional_empirical_mass():
    import pytest
    # Binary floating point rounding previously included a second observation
    # at n=20, confidence=.95, and averaged -20% with -1%.
    exact = historical_tail_risk([-.20, -.01] + [.005]*18)
    assert exact.expected_shortfall == pytest.approx(.20)
    assert exact.var_loss == pytest.approx(.01)
    assert exact.empirical_tail_observation_mass == pytest.approx(1)
    fractional = historical_tail_risk([-.20, -.02] + [.005]*28)
    assert fractional.expected_shortfall == pytest.approx((.20+.5*.02)/1.5)
    assert fractional.var_loss == pytest.approx(.02)
    assert fractional.empirical_tail_observation_mass == pytest.approx(1.5)


def test_tail_risk_uses_unfloored_losses_before_final_nonnegative_floor():
    import pytest
    # The worst half of this distribution comprises one loss and one gain.
    report = historical_tail_risk([-.04, .01, .08, .09, .12], .51)
    assert report.expected_shortfall == 0.
    assert historical_tail_risk([-.04,.01,.08], .51).expected_shortfall == pytest.approx((.04-.47*.01)/1.47)


def test_tail_risk_strict_finite_inputs():
    import pytest
    for values in ([True,.1], ["0.1"], [float("nan")], [-1.01], [complex(1,2)], [10**400]):
        with pytest.raises(ValueError):
            historical_tail_risk(values)
    for confidence in (True, ".95", float("inf"), .5, 1.):
        with pytest.raises(ValueError):
            historical_tail_risk([.1], confidence)


def test_replay_scorecard_reports_tail_loss_only_with_empirical_support():
    import pytest
    from datetime import datetime, timedelta, timezone
    from math import log1p
    from ict_smc_quant.risk_advanced import closed_replay_metrics
    start = datetime(2026,1,1,tzinfo=timezone.utc)
    rets = [-.2,-.01]+[.005]*28
    events = [(start+timedelta(days=i),log1p(r)) for i,r in enumerate(rets)]
    report = closed_replay_metrics(events,start.date(),events[-1][0].date())
    assert report["closed_trade_expected_shortfall_95"] == pytest.approx((.2+.005)/1.5)
    assert report["closed_trade_var_95"] == pytest.approx(.01)
    assert report["closed_trade_tail_status"] == "computed_closed_trade_proxy"
    assert report["closed_trade_tail_observation_mass"] == pytest.approx(1.5)
    small = closed_replay_metrics(events[:19],start.date(),events[-1][0].date())
    assert small["closed_trade_expected_shortfall_95"] is None
    assert small["closed_trade_var_95"] is None
    assert small["closed_trade_tail_status"] == "insufficient_sample"
    assert report["execution_authorized"] is False


def test_tail_risk_ties_and_sub_one_tail_mass():
    import pytest
    import json
    from dataclasses import asdict
    report = historical_tail_risk([-.03]*20,.95)
    assert report.var_loss == pytest.approx(.03)
    assert report.expected_shortfall == pytest.approx(.03)
    one = historical_tail_risk([-1.], .9999999999999999)
    assert one.expected_shortfall == 1.
    assert one.var_loss == 1.
    assert 0 < one.empirical_tail_observation_mass < 1
    assert one.execution_authorized is False
    json.dumps(asdict(one),allow_nan=False)


def _weekly_replay(weeks):
    from datetime import datetime, timedelta, timezone
    from math import log1p
    from ict_smc_quant.risk_advanced import closed_replay_metrics
    start=datetime(2026,1,5,tzinfo=timezone.utc) # Monday
    events=[(start+timedelta(weeks=i,minutes=j),log1p(r))
            for i,week in enumerate(weeks) for j,r in enumerate(week)]
    return closed_replay_metrics(events,start.date(),(start+timedelta(weeks=len(weeks))).date())


def test_weekly_kelly_sensitivity_consistent_positive_net_edge():
    import pytest
    import json
    r=_weekly_replay([[.02,-.01]*4 for _ in range(8)])
    assert r["kelly_week_blocks"]==8
    assert r["kelly_uncertainty_status"]=="positive_sensitivity_diagnostic_only"
    assert r["weekly_block_net_expectancy_lower"]==pytest.approx(.005)
    assert r["weekly_block_raw_kelly_lower"]==pytest.approx(.25)
    assert r["conservative_quarter_kelly_diagnostic"]==pytest.approx(.005)
    assert r["conservative_quarter_kelly_diagnostic"]<=r["quarter_kelly_diagnostic"]
    assert r["execution_authorized"] is False
    json.dumps(r,allow_nan=False)


def test_weekly_kelly_sensitivity_one_week_driven_edge_abstains():
    r=_weekly_replay([[.08,-.01]*4]+[[.005,-.01]*4 for _ in range(7)])
    assert r["mean_net_trade_return"]>0
    assert r["quarter_kelly_diagnostic"]>0
    assert r["weekly_block_net_expectancy_lower"]<0
    assert r["conservative_quarter_kelly_diagnostic"]==0
    assert r["kelly_uncertainty_status"]=="nonpositive_or_fragile_edge"


def test_weekly_kelly_sensitivity_requires_two_sided_post_deletion():
    r=_weekly_replay([[.02]*60]+[[-.01]*5 for _ in range(8)])
    assert r["quarter_kelly_diagnostic"]>0
    assert r["kelly_week_blocks"]==9
    assert r["kelly_uncertainty_status"]=="insufficient_two_sided_after_block_deletion"
    assert r["weekly_block_raw_kelly_lower"] is None
    assert r["conservative_quarter_kelly_diagnostic"]==0


def test_weekly_kelly_sensitivity_does_not_count_intraday_trades_as_weeks():
    r=_weekly_replay([[.02,-.01]*60 for _ in range(4)])
    assert r["kelly_week_blocks"]==4
    assert r["kelly_uncertainty_status"]=="insufficient_weekly_blocks"
    assert r["conservative_quarter_kelly_diagnostic"]==0
    assert r["weekly_block_net_expectancy_lower"] is None


def test_weekly_kelly_sensitivity_flat_closures_and_sample_limits():
    import pytest
    r=_weekly_replay([[.02,-.01,0.,0.]*4 for _ in range(8)])
    assert r["weekly_block_net_expectancy_lower"]==pytest.approx(.0025)
    assert r["weekly_block_raw_kelly_lower"]==pytest.approx(.25)
    assert r["kelly_nonflat_win_probability"]==.5
    assert r["win_rate"]==.25
    # Enough active weeks, but fewer than 30 nonflat returns after a deletion.
    r=_weekly_replay([[.02,-.01]*2 for _ in range(8)])
    assert r["kelly_uncertainty_status"]=="insufficient_two_sided_after_block_deletion"
    assert r["conservative_quarter_kelly_diagnostic"]==0
    long=_weekly_replay([[0.]*5001])
    assert long["kelly_uncertainty_status"]=="above_diagnostic_sample_limit"
    assert long["kelly_week_blocks"] is None
    assert long["weekly_block_raw_kelly_lower"] is None
