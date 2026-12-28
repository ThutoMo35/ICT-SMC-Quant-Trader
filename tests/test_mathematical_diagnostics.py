import unittest
from datetime import datetime, timezone, timedelta
import pytest
np=pytest.importorskip("numpy")
pytest.importorskip("scipy")
from scipy.stats import f_oneway
from ict_smc_quant.mathematical_diagnostics import group_comparison, risk_inequality_diagnostics, set_diagnostics, causal_vector_trajectory

class TestMathDiagnostics(unittest.TestCase):
    def test_anova_matches_scipy(self):
        a=[1,2,3,4];b=[5,6,8,7];c=[2,2,3,5]
        r=group_comparison(['a']*4+['b']*4+['c']*4,a+b+c)
        self.assertAlmostEqual(r['statistic'],f_oneway(a,b,c).statistic)
        self.assertEqual(r['df_residual'],9);self.assertIsNone(r['permutation_p'])
    def test_manova_two_group_equivalence(self):
        a=np.array([[0,0],[1,0],[0,1],[1,1],[2,0]],float)
        b=np.array([[2,1],[4,1],[2,3],[3,3],[4,2]],float)
        r=group_comparison(['a']*5+['b']*5,np.vstack([a,b]),multivariate=True)
        e=(a-a.mean(0)).T@(a-a.mean(0))+(b-b.mean(0)).T@(b-b.mean(0))
        d=a.mean(0)-b.mean(0);t2=2.5*d@np.linalg.inv(e/8)@d
        self.assertAlmostEqual(r['statistic'],t2/(t2+8))
        self.assertIsNone(r['permutation_p'])
    def test_sample_and_rank_guards(self):
        for labels,y,m in [(['a','b'],[1,2],False),
                (['a']*3+['b']*3,[[1,2],[2,4],[3,6],[4,8],[5,10],[6,12]],True),
                (['a']*2+['b']*2,[1,1,2,2],False),
                (['a']*2+['b']*2,[1,float('nan'),2,3],False)]:
            with self.assertRaises(ValueError):group_comparison(labels,y,multivariate=m)
    def test_block_permutation_reproducible(self):
        lab=['a']*4+['b']*4;obs=[1,2,3,4,5,6,7,9];blocks=['a1']*2+['a2']*2+['b1']*2+['b2']*2
        opts=dict(block_ids=blocks,assume_exchangeable_blocks=True,permutations=199,seed=1)
        x=group_comparison(lab,obs,**opts);y=group_comparison(lab,obs,**opts)
        self.assertEqual(x,y);self.assertTrue(0<x['permutation_p']<=1)
        with self.assertRaises(ValueError):group_comparison(lab,obs,block_ids=blocks)
        with self.assertRaises(ValueError):group_comparison(lab,obs,block_ids=['a1','a2','a1','a2','b1','b1','b2','b2'],assume_exchangeable_blocks=True)
    def test_risk_margins_and_set(self):
        r=risk_inequality_diagnostics(projected_loss=100,loss_budget=100,
            projected_drawdown=.12,drawdown_cap=.1,estimated_round_trip_cost=5,cost_cap=10,
            estimated_net_reward=150,minimum_reward_risk=2)
        self.assertEqual(r['violated'],['net_reward_ge_minimum_rr_times_loss','projected_drawdown_le_cap'])
        self.assertEqual(r['margins']['projected_loss_le_budget'],0)
        s=set_diagnostics({'news_clear','valid_zone'},{'valid_zone','stale_quote'},{'stale_quote'})
        self.assertEqual(s['missing_required'],['news_clear']);self.assertEqual(s['prohibited_observed'],['stale_quote'])
    def test_causal_velocity_and_future_reject(self):
        now=datetime(2026,12,28,tzinfo=timezone.utc);a=now-timedelta(seconds=10)
        first=(a,a,{'x':2.,'y':8.});last=(now,now,{'x':6.,'y':3.})
        r=causal_vector_trajectory([first,last],as_of=now,feature_scales={'x':2.,'y':1.})
        self.assertEqual(r['trajectory'][0]['velocity_per_second'],{'x':.2,'y':-.5})
        with self.assertRaises(ValueError):causal_vector_trajectory([first,last],as_of=a,feature_scales={'x':2.,'y':1.})
        with self.assertRaises(ValueError):causal_vector_trajectory([last,first],as_of=now,feature_scales={'x':2.,'y':1.})
if __name__=='__main__': unittest.main()
