import unittest
import pytest
np=pytest.importorskip("numpy")
pd=pytest.importorskip("pandas")
pytest.importorskip("sklearn")
from scripts.fx_predictive_tuning_reference import features, split, FEATURES, losses, bootstrap_delta
class Tests(unittest.TestCase):
    def bars(self,n=2500):
        dates=pd.bdate_range('2000-01-03',periods=n)
        p=1+np.arange(n)*1e-4
        return pd.DataFrame({'date':dates.strftime('%Y-%m-%d'),'open':p,'high':p*1.01,'low':p*.99,'close':p*1.001})
    def test_future_change_does_not_change_features(self):
        raw=self.bars(60); a,_=features(raw,'EURUSD','2100-01-01')
        raw.loc[40:,['open','high','low','close']]*=2
        b,_=features(raw,'EURUSD','2100-01-01')
        mark=pd.Timestamp(raw.date.iloc[39])
        np.testing.assert_allclose(a.loc[a.date==mark,FEATURES],b.loc[b.date==mark,FEATURES])
        mark=pd.Timestamp(raw.date.iloc[38])
        self.assertNotEqual(a.loc[a.date==mark,'future_return'].iloc[0],b.loc[b.date==mark,'future_return'].iloc[0])
    def test_label_uses_next_open_to_following_open(self):
        raw=self.bars(60); a,_=features(raw,'EURUSD','2100-01-01')
        row=a.iloc[0]; i=list(raw.date).index(str(row.date.date()))
        self.assertAlmostEqual(row.future_return,np.log(raw.open.iloc[i+2]/raw.open.iloc[i+1]))
        self.assertEqual(row.label_end,pd.Timestamp(raw.date.iloc[i+2]))
    def test_purge_by_label_maturity(self):
        a,_=features(self.bars(),'EURUSD','2100-01-01')
        tr,va=split(a,'2007-01-01','2009-01-01')
        self.assertLess(tr.label_end.max(),pd.Timestamp('2006-12-25'))
        self.assertLess(va.label_end.max(),pd.Timestamp('2009-01-01'))
    def test_identical_forecasts_zero_block_delta(self):
        a,_=features(self.bars(60),'EURUSD','2100-01-01')
        p=np.full(len(a),.5)
        self.assertEqual(bootstrap_delta(p,p,a),[0.,0.])
if __name__=='__main__': unittest.main()
