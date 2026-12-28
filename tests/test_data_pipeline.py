import unittest
from datetime import datetime, timedelta, timezone
from ict_smc_quant.contracts import MarketBar
from ict_smc_quant.data_pipeline import (
    align_higher_timeframe, build_activity_bars, engineer_features,
    forex_session_flags, fractional_difference, timeframe_seconds,
)

UTC = timezone.utc
def bar(t, tf="M5", o=1.0, h=1.1, l=0.9, c=1.02, v=10):
    return MarketBar("EURUSD", "TEST", tf, t, t + timedelta(minutes=1),
                     o, h, l, c, v, "tick", True)

class PipelineTests(unittest.TestCase):
    def test_feature_rows_are_causal_and_versioned(self):
        t = datetime(2026, 1, 1, tzinfo=UTC)
        rows = engineer_features([bar(t + timedelta(minutes=5*i)) for i in range(5)])
        self.assertEqual(len(rows), 5)
        self.assertEqual(rows[-1].schema_version, "features-v1")
        self.assertEqual(rows[0].values["log_return_1"], 0.0)

    def test_mt5_timeframe_parser(self):
        self.assertEqual(timeframe_seconds("H4"), 14400)
        self.assertEqual(timeframe_seconds("M5"), 300)

    def test_htf_bar_must_be_closed_and_received(self):
        t = datetime(2026, 1, 1, tzinfo=UTC)
        htf = bar(t, "H4")
        self.assertIsNone(align_higher_timeframe(t + timedelta(hours=3, minutes=59), [htf]))
        self.assertEqual(align_higher_timeframe(t + timedelta(hours=4, minutes=1), [htf]), htf)

    def test_activity_bars(self):
        t = datetime(2026, 1, 1, tzinfo=UTC)
        bars = [bar(t + timedelta(minutes=5*i), v=5) for i in range(5)]
        result = build_activity_bars(bars, 10)
        self.assertEqual(len(result), 2)
        self.assertEqual(result[0].volume, 10)

    def test_fractional_difference(self):
        out = fractional_difference([1, 2, 3, 4], 0.5)
        self.assertEqual(len(out), 4)
        self.assertEqual(out[0], 1)

    def test_forex_rollover_window(self):
        t = datetime(2026, 1, 1, 22, 0, tzinfo=UTC)
        self.assertTrue(forex_session_flags(t)["rollover_block"])

if __name__ == "__main__":
    unittest.main()

def test_strict_fixed_width_fractional_difference_has_no_partial_warmup_or_future():
    from ict_smc_quant.data_pipeline import fractional_difference
    xs=[1.,2.,3.,4.,5.,6.]
    a=fractional_difference(xs, .5, threshold=.07, full_window=True)
    assert a[:2]==[None,None] and a[2] is not None
    assert a==fractional_difference(xs+[9999.],.5,threshold=.07,full_window=True)[:len(xs)]
