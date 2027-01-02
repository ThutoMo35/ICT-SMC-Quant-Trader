from datetime import timedelta
from scripts.hybrid_adaptive_replay import past,select_month,TEST_START,GAP,LOOKBACK

def test_adaptive_retrain_uses_only_mature_labels_and_trailing_window():
    cutoff=TEST_START
    def item(signal,exit):return ({"signal_available_at":signal,"at":exit},[1.],1)
    valid=item(cutoff-timedelta(days=4),cutoff-timedelta(days=3))
    old=item(cutoff-LOOKBACK-timedelta(seconds=1),cutoff-LOOKBACK)
    boundary=item(cutoff-timedelta(days=3),cutoff-GAP)
    future=item(cutoff+timedelta(days=1),cutoff+timedelta(days=2))
    assert past([valid,old,boundary,future],cutoff)==[valid]
    assert past([valid,old,boundary,future],cutoff,False)==[valid,old]
    assert select_month([valid,old,boundary,future],cutoff,cutoff+timedelta(days=31))==[future]
