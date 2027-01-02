import unittest,datetime
from scripts.locked_daily_reference import features,stop_fill,replay
class TestLockedDaily(unittest.TestCase):
 def test_gap_and_stop_fill(self):
  self.assertEqual(stop_fill(1,95,90,101,89),90)
  self.assertEqual(stop_fill(-1,105,110,112,101),110)
  self.assertEqual(stop_fill(1,95,100,102,90),95)
  self.assertEqual(stop_fill(-1,105,100,108,99),105)
  self.assertIsNone(stop_fill(1,95,100,102,96))
 def test_feature_prefix_invariant(self):
  zero=datetime.date(2000,1,1)
  rows=[(zero+datetime.timedelta(days=i),100+i*.1,101+i*.1,99+i*.1,100+i*.1) for i in range(350)]
  ar,sg=features(rows); ar2,sg2=features(rows[:300])
  self.assertEqual(ar[:300],ar2)
  for name in sg:self.assertEqual(sg[name][:300],sg2[name])
 def test_boundary_open_not_future_close(self):
  zero=datetime.date(2010,1,1)
  rows=[(zero+datetime.timedelta(days=i),100.,101.,99.,100.) for i in range(260)]
  ar,sg=features(rows)
  r=replay(rows,ar,[1]*len(rows),253,259,20)
  changed=rows.copy();changed[-1]=(rows[-1][0],100.,1000.,99.,999.)
  self.assertEqual(r,replay(changed,ar,[1]*len(rows),253,259,20))
if __name__=='__main__':unittest.main()
