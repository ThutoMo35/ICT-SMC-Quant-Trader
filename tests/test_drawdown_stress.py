import math,unittest
from ict_smc_quant.drawdown_stress import conditional_drawdown_at_risk,trade_sequence_stress

class DrawdownStressTests(unittest.TestCase):
    def test_known_path_and_equivalent_units(self):
        a=[-.1]+[0]*19
        x=conditional_drawdown_at_risk(a,return_unit="simple_fraction")
        y=conditional_drawdown_at_risk([math.log1p(r) for r in a],return_unit="log_return")
        self.assertAlmostEqual(x.conditional_drawdown_at_risk,.1)
        self.assertAlmostEqual(x.max_drawdown,.1)
        self.assertAlmostEqual(x.conditional_drawdown_at_risk,y.conditional_drawdown_at_risk)
        self.assertFalse(x.execution_authorized)
    def test_fractional_mass(self):
        # 19 flat points, one 10% and one 20% drawdown: tail=1.05 points.
        r=conditional_drawdown_at_risk([0]*19+[-.1,-1/9],return_unit="simple_fraction")
        self.assertAlmostEqual(r.empirical_tail_observation_mass,1.05)
        self.assertAlmostEqual(r.conditional_drawdown_at_risk,(.2+.05*.1)/1.05)
    def test_positive_only_and_seeded_reproducibility(self):
        r=trade_sequence_stress([.01]*30,return_unit="simple_fraction",replications=1000)
        self.assertEqual(r["trade_permutation"]["p99_max_drawdown"],0.)
        self.assertEqual(r["moving_block_bootstrap"]["p99_max_drawdown"],0.)
        seq=[-.02,.03,-.03,.04,-.01]*6
        a=trade_sequence_stress(seq,return_unit="simple_fraction",replications=1000,seed=7)
        b=trade_sequence_stress(seq,return_unit="simple_fraction",replications=1000,seed=7)
        self.assertEqual(a,b)
        self.assertAlmostEqual(a["observed_max_drawdown"],.03067318)
        self.assertFalse(a["execution_authorized"])
        for m in ("trade_permutation","moving_block_bootstrap"):
            d=a[m];self.assertLessEqual(d["p50_max_drawdown"],d["p95_max_drawdown"])
            self.assertLessEqual(d["p95_max_drawdown"],d["p99_max_drawdown"])
            self.assertLessEqual(d["p99_max_drawdown"],d["worst_max_drawdown"])
    def test_invalid_inputs_fail_closed(self):
        for seq,unit in [([0]*19,"simple_fraction"),([0]*20,"USD"),
                         ([0]*19+[float("nan")],"log_return"),
                         ([0]*19+[-1],"simple_fraction"),([0]*19+[True],"simple_fraction")]:
            with self.assertRaises(ValueError):conditional_drawdown_at_risk(seq,return_unit=unit)
        with self.assertRaises(ValueError):conditional_drawdown_at_risk([0]*20,return_unit="simple_fraction",confidence=.99)
        for kw in [dict(seed=-1),dict(replications=500),dict(block_size=8),dict(block_size=True)]:
            with self.assertRaises(ValueError):trade_sequence_stress([0]*30,return_unit="simple_fraction",**kw)
        with self.assertRaises(ValueError):trade_sequence_stress([0]*29,return_unit="simple_fraction")
    def test_negative_only(self):
        x=trade_sequence_stress([-.01]*30,return_unit="simple_fraction",replications=1000)
        expected=1-.99**30
        self.assertAlmostEqual(x["trade_permutation"]["p99_max_drawdown"],expected)
        self.assertAlmostEqual(x["moving_block_bootstrap"]["p99_max_drawdown"],expected)

if __name__=="__main__":unittest.main()
