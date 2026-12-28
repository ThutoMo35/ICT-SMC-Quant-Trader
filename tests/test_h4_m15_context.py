from datetime import datetime, timedelta, timezone
from dataclasses import replace
import pytest
from ict_smc_quant.contracts import MarketBar
from ict_smc_quant.crt_orb import h4_m15_context

T = datetime(2025, 1, 2, tzinfo=timezone.utc)
STEP = timedelta(minutes=15)

def fixture(bearish=False):
    def make(t, tf, duration, prices):
        o,h,l,c = prices
        if bearish:
            o,h,l,c = 200-o,200-l,200-h,200-c
        return MarketBar("X","SIM",tf,t,t+duration,o,h,l,c)
    ref = make(T,"4h",16*STEP,(96,110,90,105))
    rows = [(93,94,92,93)]*3 + [
        (92,93,89,92), (92,94,91,93), (93,100,92,99),
        (99,101,95,100), (100,101,94.5,98)]
    bars = [make(T+(13+i)*STEP,"15m",STEP,p) for i,p in enumerate(rows)]
    return ref,bars

@pytest.mark.parametrize("bearish",[False,True])
def test_sequence(bearish):
    ref,bars = fixture(bearish)
    result = h4_m15_context(ref,bars,as_of=bars[-1].received_at)
    assert result["qualified"]
    assert result["direction"] == ("bearish" if bearish else "bullish")
    assert not result["execution_authorized"]
    assert not h4_m15_context(ref,bars[:-1],as_of=bars[-2].received_at)["qualified"]

def test_future_and_expiry():
    ref,bars = fixture()
    assert not h4_m15_context(ref,bars,as_of=bars[-2].received_at)["qualified"]
    assert not h4_m15_context(ref,bars,as_of=T+32*STEP)["qualified"]
    assert not h4_m15_context(replace(ref,is_closed=False),bars,as_of=bars[-1].received_at)["qualified"]

def test_missing_bar():
    ref,bars = fixture()
    assert not h4_m15_context(ref,bars[:4]+bars[5:],as_of=bars[-1].received_at)["qualified"]
