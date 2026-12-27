from datetime import datetime, timedelta, timezone
import pytest
from ict_smc_quant.massive_research import massive_forex_bars, run_massive_forex_research

START = datetime(2026, 12, 14, tzinfo=timezone.utc)
END = START + timedelta(days=5)
def rows():
    return [dict(t=int((START+timedelta(days=i)).timestamp()*1000),
        o=1.07,h=1.09,l=1.06,c=1.075+i*.001,v=100) for i in range(5)]
def parse(data, **kw):
    args=dict(ticker="C:EURUSD",timeframe="D1",start=START,end=END,retrieved_at=END)
    args.update(kw)
    return massive_forex_bars(data, **args)
def test_dates_and_provenance():
    bars=parse(rows())
    assert len(bars)==5 and bars[0].timestamp==START
    assert bars[-1].received_at==END and bars[0].volume_type=="unknown"
def test_outside_range():
    with pytest.raises(ValueError,match="out-of-range"):
        parse(rows(),start=START+timedelta(days=1))
def test_duplicate():
    with pytest.raises(ValueError,match="duplicate"):
        parse([rows()[0]]*2)
def test_incomplete():
    with pytest.raises(ValueError,match="incomplete"):
        parse(rows(),retrieved_at=END-timedelta(hours=1))
def test_research_rejects_early_issue():
    with pytest.raises(ValueError,match="precedes"):
        run_massive_forex_research(rows(),ticker="C:EURUSD",timeframe="D1",
            start=START,end=END,retrieved_at=END,issued_at=START)
