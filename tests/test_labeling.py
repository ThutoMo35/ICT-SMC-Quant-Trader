import unittest
from datetime import datetime, timedelta, timezone
from ict_smc_quant.contracts import MarketBar, SetupCandidate
from ict_smc_quant.labeling import SpreadObservation, TripleBarrierConfig, triple_barrier_label

UTC = timezone.utc
T = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
def bar(i, o=1.0, h=1.01, l=0.99, c=1.0):
    t = T + timedelta(minutes=5*i)
    return MarketBar("EURUSD", "TEST", "M5", t, t+timedelta(minutes=5),
                     o, h, l, c, 10, "tick", True)
def setup(direction="bullish", invalidation=0.98):
    return SetupCandidate("setup-1", "EURUSD", "TEST", "M5", "fvg", direction,
                          T, 80, {}, 1.0, invalidation)
def spreads(bars, value=0.0002):
    return [SpreadObservation(b.timestamp, value) for b in bars]

class TripleBarrierTests(unittest.TestCase):
    def test_take_profit_label(self):
        future = [bar(1, h=1.05, l=1.0, c=1.04)]
        result = triple_barrier_label(setup(), future, entry_mid=1.0,
            entry_spread=0.0002, spreads=spreads(future),
            config=TripleBarrierConfig(take_profit_r=1, stop_loss_r=1))
        self.assertEqual(result.outcome, "take_profit")
        self.assertEqual(result.label, 1)

    def test_stop_first_when_both_hit(self):
        future = [bar(1, h=1.05, l=0.95, c=1.0)]
        result = triple_barrier_label(setup(), future, entry_mid=1.0,
            entry_spread=0.0002, spreads=spreads(future),
            config=TripleBarrierConfig(take_profit_r=1, stop_loss_r=1))
        self.assertEqual(result.outcome, "stop_loss")
        self.assertEqual(result.label, 0)

    def test_requires_historical_spread_for_each_bar(self):
        future = [bar(1)]
        with self.assertRaises(ValueError):
            triple_barrier_label(setup(), future, entry_mid=1.0,
                entry_spread=0.0002, spreads=[])

    def test_rollover_spread_penalty(self):
        t = datetime(2026, 1, 1, 22, 0, tzinfo=UTC)
        b = MarketBar("EURUSD", "TEST", "M5", t, t+timedelta(minutes=5),
                      1, 1.01, 0.99, 1, 10, "tick", True)
        s = SetupCandidate("s", "EURUSD", "TEST", "M5", "fvg", "bullish",
                           t-timedelta(minutes=5), 80, {}, 1, 0.98)
        result = triple_barrier_label(s, [b], entry_mid=1,
            entry_spread=0.0002, spreads=[SpreadObservation(t, 0.0002)],
            config=TripleBarrierConfig(rollover_spread_multiplier=2))
        self.assertAlmostEqual(result.entry_spread, 0.0004)
        self.assertTrue(result.rollover_penalty_applied)

if __name__ == "__main__":
    unittest.main()
