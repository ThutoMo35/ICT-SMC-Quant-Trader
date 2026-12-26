from datetime import datetime,timedelta,timezone
from dataclasses import replace
import pytest
from ict_smc_quant.contracts import MarketBar
from ict_smc_quant.supertrend import supertrend

def bars():
    t=datetime(2026,1,1,tzinfo=timezone.utc)
    return [MarketBar("EURUSD","TEST","M5",t+timedelta(minutes=5*i),t+timedelta(minutes=5*(i+1)),1+i*.001,1.0002+i*.001,.9998+i*.001,1+i*.001) for i in range(40)]

def test_warmup_and_prefix():
    b=bars()
    x=supertrend(b,b[-1].received_at)
    assert x[:9]==((None,None),)*9
    assert x[-1][1]==1
    assert supertrend(b[:20],b[19].received_at)==x[:20]

def test_late_data():
    b=bars()
    b[0]=replace(b[0],received_at=b[-1].received_at+timedelta(days=1))
    with pytest.raises(ValueError): supertrend(b,b[-1].received_at)
