import unittest
from ict_smc_quant.validation import (
    binary_brier_score, deflated_sharpe_ratio, expected_calibration_error,
    purged_walk_forward, spread_adjusted_return,
)

class ValidationTests(unittest.TestCase):
    def test_purge_overlapping_labels_and_embargo(self):
        folds = purged_walk_forward(30, min_train_size=10, test_size=5,
                                    label_end_indices=[i+2 if i+2 < 30 else i for i in range(30)],
                                    embargo=2)
        self.assertTrue(folds)
        self.assertNotIn(8, folds[0].train_indices)
        self.assertEqual(folds[0].test_indices, (10, 11, 12, 13, 14))

    def test_spread_adjusted_long_return(self):
        result = spread_adjusted_return(1, 1.0, 1.01, 0.002, 0.002)
        self.assertLess(result, 0.01)

    def test_calibration_metrics(self):
        self.assertAlmostEqual(binary_brier_score([0.9, 0.1], [1, 0]), 0.01)
        self.assertAlmostEqual(expected_calibration_error([0.9, 0.1], [1, 0]), 0.1)

    def test_dsr_probability_bounded(self):
        value = deflated_sharpe_ratio(1.0, 252, 20)
        self.assertGreaterEqual(value, 0)
        self.assertLessEqual(value, 1)

if __name__ == "__main__":
    unittest.main()

def test_past_only_gap_applies_to_label_end_not_only_start():
    ends=list(range(30))
    ends[5]=9
    ends[6]=8
    fold=purged_walk_forward(30,min_train_size=10,test_size=5,label_end_indices=ends,embargo=2)[0]
    assert {5,6}.issubset(fold.embargoed_indices)
    assert all(ends[i]<8 for i in fold.train_indices)


def test_probability_reliability_low_entropy_can_be_completely_wrong():
    import pytest
    from ict_smc_quant.validation import binary_reliability_report
    r=binary_reliability_report([.99,.01]*20,[0,1]*20)
    assert r["observations"]==40 and r["high_confidence_count"]==40
    assert r["high_confidence_error_rate"]==1.
    assert r["classwise_ece"]==pytest.approx(.99)
    assert r["brier_score"]==pytest.approx(.9801)
    assert r["mean_normalized_entropy"]<.1
    assert r["calibration_verified"] is False
    assert r["execution_authorized"] is False


def test_probability_reliability_explicit_bins_and_boundary_support():
    import pytest
    from ict_smc_quant.validation import binary_reliability_report
    r=binary_reliability_report([0.]*10+[.5]*20+[1.]*10,[0]*10+[0,1]*10+[1]*10)
    assert r["classwise_ece"]==pytest.approx(0.)
    assert r["bins"][0]["count"]==10 and r["bins"][0]["observed_positive_rate"]==0.
    assert r["bins"][5]["count"]==20 and r["bins"][5]["observed_positive_rate"]==.5
    assert r["bins"][9]["count"]==10 and r["bins"][9]["observed_positive_rate"]==1.
    assert r["bins"][1]["count"]==0 and r["bins"][1]["mean_probability"] is None
    assert r["high_confidence_error_rate"]==0.
    assert r["supported_bin_observations"]==40
    assert r["calibration_verified"] is False


def test_probability_reliability_small_and_sparse_samples():
    from ict_smc_quant.validation import binary_reliability_report
    x=binary_reliability_report([.9]*5,[1]*5)
    assert x["status"]=="insufficient_observations"
    assert x["classwise_ece"] is None and x["high_confidence_error_rate"] is None
    x=binary_reliability_report([.05,.15,.25,.35,.45,.55,.65,.75,.85,.95]*3,[0,1]*15)
    assert x["status"]=="descriptive_only_sparse_bins"
    assert x["supported_bin_observations"]==0
    assert x["classwise_ece"] is not None


def test_strict_binary_probability_metrics_reject_non_numeric_or_boolean():
    import pytest
    from ict_smc_quant.validation import binary_reliability_report
    for fn in (binary_brier_score,expected_calibration_error,binary_reliability_report):
        for p,y in (([True],[1]),([".5"],[1]),([float("nan")],[0]),([.5],[True]),([.5],[1.]),([1.01],[1]),([10**400],[1])):
            with pytest.raises(ValueError):
                fn(p,y)
    for bins in (True,0,2.5,101):
        with pytest.raises(ValueError):
            expected_calibration_error([.5],[0],bins=bins)


def test_reliability_fixed_confidence_edge_and_single_class():
    import pytest
    from ict_smc_quant.validation import binary_reliability_report
    r=binary_reliability_report([.2,.8]*20,[1]*40)
    assert r["status"]=="descriptive_only_single_class"
    assert r["high_confidence_count"]==40
    assert r["high_confidence_errors"]==20
    assert r["classwise_ece"]==pytest.approx(.5)
    assert not r["both_classes_present"]
    assert not r["promotion_allowed"]
