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
