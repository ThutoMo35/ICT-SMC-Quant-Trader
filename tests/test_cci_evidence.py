from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
import pytest
from ict_smc_quant.quant_evidence import cci_features

def bars(n, flat=False):
    start=datetime(2020,1,1,tzinfo=timezone.utc)
    return [SimpleNamespace(instrument="TEST",venue="TEST",timeframe="M1",
        timestamp=start+timedelta(minutes=i),received_at=start+timedelta(minutes=i+1),
        is_closed=True,high=100+(0 if flat else i),low=100+(0 if flat else i),
        close=100+(0 if flat else i)) for i in range(n)]

def test_cci_linear():
    b=bars(20)
    f=cci_features(b,b[-1].received_at)
    assert f["cci_14"]==pytest.approx(6.5/(.015*3.5))
    assert f["cci_6"]==pytest.approx(2.5/(.015*1.5))
    assert f["cci_trend_6"]==1

def test_cci_warmup_and_flat():
    for b in (bars(5),bars(20,True)):
        assert all(v is None for v in cci_features(b,b[-1].received_at).values())

def test_cci_future_receipt():
    b=bars(20)
    with pytest.raises(ValueError):
        cci_features(b,b[-2].received_at)
