from datetime import datetime,timezone,timedelta
import pytest
from ict_smc_quant.market_context import value_area,tpo_profile,book_imbalance,MacroRelease
from ict_smc_quant.quant_evidence import mean_reversion_fit

def test_value_area():
    assert value_area([1,8,2])==(1,1,1)
    assert value_area([3,4,3])==(1,0,1)

def test_tpo():
    p=tpo_profile([(100,102),(101,103)],1)
    assert p["poc_tick"]==101 and p["kind"]=="range_tpo_proxy"
    with pytest.raises(ValueError): tpo_profile([(1,1000000)],1)

def test_depth():
    assert book_imbalance([(99,3)],[(101,1)])==0.5
    with pytest.raises(ValueError): book_imbalance([(101,3)],[(101,1)])

def test_macro_vintage():
    t=datetime(2026,1,1,tzinfo=timezone.utc)
    r=MacroRelease("CPI","percentage points",0.4,0.2,t-timedelta(days=1),t,t+timedelta(seconds=1),"fixture")
    with pytest.raises(ValueError): r.surprise(t)
    assert r.surprise(t+timedelta(seconds=1))==pytest.approx(0.2)

def test_ar_unidentifiable():
    assert mean_reversion_fit([100]*19+[110])["status"]=="unidentifiable_fit"
