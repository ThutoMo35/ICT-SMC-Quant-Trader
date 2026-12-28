import unittest
from scripts.london_orb_locked_replay import trade,metrics
def bars():
    return {i:{'o':1.,'h':1.01,'l':.99,'c':1.} for i in range(8,16)}
class TestReplay(unittest.TestCase):
    def test_no_breakout_abstains(self):
        self.assertIsNone(trade(bars()))
    def test_gap_stop_is_adverse(self):
        h=bars()
        h[10].update(c=1.02,h=1.02)
        h[11].update(o=1.02,l=1.01,h=1.03,c=1.02)
        h[12].update(o=.98,l=.97,h=1.01,c=1.)
        self.assertAlmostEqual(trade(h),(.98-1.02)/1.02)
    def test_short_stop_and_no_same_bar_entry(self):
        h=bars()
        h[10].update(c=.98,l=.98)
        h[11].update(o=.98,l=.97,h=1.02,c=1.)
        self.assertAlmostEqual(trade(h),(.98-1.01)/.98)
    def test_cost_stress(self):
        rows=[('a',.001),('b',-.0005),('c',None)]*10
        self.assertAlmostEqual(metrics(rows,2)['net_expectancy_bps']-metrics(rows,4)['net_expectancy_bps'],2)
if __name__=='__main__': unittest.main()
