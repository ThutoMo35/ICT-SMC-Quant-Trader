from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from ict_smc_quant.regime_shocks import classify

def series():
    t=datetime(2026,1,1,tzinfo=timezone.utc)
    return [SimpleNamespace(timestamp=t+timedelta(minutes=15*i),instrument="BTCUSDT",venue="test",timeframe="15m",is_closed=True,open=100.,high=101.,low=99.,close=100.) for i in range(22)]

def evaluate(b):
    return classify(b,as_of=b[-1].timestamp+timedelta(minutes=15))

def test_range():
    assert evaluate(series())["regime"]=="range"

def test_crash():
    b=series()
    b[-1].low=85.; b[-1].close=86.
    assert evaluate(b)["regime"]=="crash_proxy"
    assert evaluate(b)["entry_review_blocked"]

def test_gap():
    b=series()
    b[-1].open=104.; b[-1].high=105.; b[-1].low=103.; b[-1].close=104.
    assert evaluate(b)["regime"]=="gap"
    assert evaluate(b)["entry_review_blocked"]

def test_missing():
    b=series(); b.pop(5)
    assert evaluate(b)["regime"]=="data_discontinuity"
