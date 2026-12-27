from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
import pytest
from ict_smc_quant.forecast import return_diagnostics

def bars(returns):
    t=datetime(2020,1,1,tzinfo=timezone.utc)
    price=100.
    result=[]
    for i,r in enumerate([0.]+returns):
        price*=1+r
        at=t+timedelta(minutes=i)
        result.append(SimpleNamespace(close=price,open=price,high=price,low=price,
            instrument="TEST",venue="TEST",timeframe="M1",timestamp=at,
            received_at=at+timedelta(minutes=1),is_closed=True))
    return result

def test_alternating_returns():
    b=bars([.01,-.01]*20)
    d=return_diagnostics(b,b[-1].received_at)
    assert d["ar1_slope"]==pytest.approx(-1)
    assert d["ar1_r2"]==pytest.approx(1)
    assert d["ar1_rmse"]==pytest.approx(0,abs=1e-12)

def test_missing_and_future():
    for b in (bars([0.]*30),bars([.01]*5)):
        assert all(v is None for v in return_diagnostics(b,b[-1].received_at).values())
    with pytest.raises(ValueError):
        return_diagnostics(b,b[-2].received_at)
