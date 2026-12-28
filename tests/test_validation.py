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
