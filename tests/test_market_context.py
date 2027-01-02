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


def test_daily_plan_does_not_authorize_when_news_or_model_missing():
    from datetime import datetime,timezone,timedelta
    from ict_smc_quant.market_context import daily_trading_plan
    t=datetime(2026,12,28,13,30,tzinfo=timezone.utc)
    receipt=dict(symbol='BTCUSDT',decision_at=t.isoformat(),top_down={'status':'shadow_aligned','direction':'bullish'},forecast_qualified=False,status='abstain')
    result=daily_trading_plan(t,[receipt]);assert result['status']=='no_trade_plan' and not result['execution_authorized']
    assert 'no_qualified_net_edge' in result['watchlist'][0]['reasons'] and 'news_calendar_unverified_or_blackout' in result['watchlist'][0]['reasons']
    assert result['paper_risk_limits']['max_trade_risk_fraction']==.005
    stale=daily_trading_plan(t+timedelta(minutes=16),[receipt]);assert 'stale_or_future_market_evidence' in stale['watchlist'][0]['reasons']
