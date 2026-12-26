from datetime import datetime,timedelta,timezone
import pytest
from ict_smc_quant.nasdaq_opening import Constituent,rank_constituents,opening_review,CAT

@pytest.mark.parametrize("month,hour,cat_hour",[(7,13,15),(12,14,16)])
def test_opening(month,hour,cat_hour):
    opening=datetime(2026,month,1,hour,30,tzinfo=timezone.utc)
    now=opening+timedelta(minutes=15)
    rows=[Constituent("AAPL",.2,.01,now),Constituent("MSFT",.2,.02,now)]
    assert opening.astimezone(CAT).hour==cat_hour
    args=dict(technical_direction=1,retest_confirmed=True,news_clear=True)
    result=opening_review(now,opening,opening+timedelta(hours=6),rows,**args)
    assert result["status"]=="shadow_review"
    assert not result["execution_authorized"]
    assert opening_review(opening,opening,opening+timedelta(hours=6),rows,**args)["status"]=="abstain"

def test_rank():
    now=datetime(2026,12,1,tzinfo=timezone.utc)
    rows=[Constituent("GOOG",.03,.01,now),Constituent("GOOGL",.02,.02,now)]
    result=rank_constituents(rows,now)
    assert len(result["ranked"])==1
    assert result["weighted_return"]==pytest.approx(.014)
    with pytest.raises(ValueError):
        rank_constituents(rows,now+timedelta(minutes=6))
