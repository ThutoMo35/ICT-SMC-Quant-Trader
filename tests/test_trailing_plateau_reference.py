import datetime,unittest
from scripts.locked_daily_reference import replay
def rows(values):
 d=datetime.date(2010,1,1)
 return [(d+datetime.timedelta(days=i),*v) for i,v in enumerate(values)]
class TrailingResearchTests(unittest.TestCase):
 def test_no_same_bar_ratchet_fill_and_adverse_next_gap(self):
  b=rows([(100,101,99,100),(100,112,95,110),(104,105,103,104)])
  r=replay(b,[2]*3,[1]*3,1,2,20,(1,2))
  self.assertEqual(r['trail_updates'],1)
  self.assertEqual(r['exit_reasons'],{'trailing_gap_stop':1})
  # Gap fills 104 rather than proposed stop 106.
  expected=.005/(.06+.002)*(.04-.002-.0001)
  self.assertAlmostEqual(r['return'],expected)
 def test_intraday_high_does_not_activate(self):
  b=rows([(100,101,99,100),(100,112,95,104),(100,101,99,100)])
  r=replay(b,[2]*3,[1]*3,1,2,20,(1,2))
  self.assertEqual(r['trail_updates'],0)
  self.assertEqual(r['exit_reasons'],{'boundary':1})
 def test_widening_atr_never_loosens(self):
  b=rows([(100,101,99,100),(100,112,95,110),(109,111,107,109),(105,106,104,105)])
  r=replay(b,[2,2,10,10],[1]*4,1,3,20,(1,2))
  self.assertEqual(r['trail_updates'],1)
  self.assertEqual(r['exit_reasons'],{'trailing_gap_stop':1})
if __name__=='__main__':unittest.main()
