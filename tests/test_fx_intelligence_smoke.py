"""Synthetic FX intelligence smoke tests; not profitability evidence."""
from datetime import datetime, timedelta, timezone
from dataclasses import replace
import pytest
from ict_smc_quant.contracts import MarketBar
from ict_smc_quant.forecast import forecast_baselines
from ict_smc_quant.research_pipeline import run_research_cycle

T = datetime(2026, 1, 5, tzinfo=timezone.utc)

def series(step):
    result = []
    for i in range(40):
        price = 1.10 + step*i
        t = T + timedelta(minutes=5*i)
        result.append(MarketBar("EURUSD", "synthetic", "M5", t, t+timedelta(minutes=5),
                                price, price+0.0002, price-0.0002, price,
                                100, "tick"))
    return result

@pytest.mark.parametrize("step,direction", [(0.0001,"bullish"),(-0.0001,"bearish"),(0,"neutral")])
def test_fx_direction_baseline(step,direction):
    bars = series(step)
    cycle = run_research_cycle(bars, issued_at=bars[-1].received_at)
    assert cycle.forecasts[0].expected_return == 0
    assert cycle.forecasts[1].predicted_direction.value == direction
    assert all(f.confidence is None for f in cycle.forecasts)
    assert cycle == run_research_cycle(bars, issued_at=bars[-1].received_at)

@pytest.mark.parametrize("engine",[forecast_baselines,run_research_cycle])
def test_delayed_earlier_bar_rejected(engine):
    bars = series(0.0001)
    cutoff = bars[-1].received_at
    bars[0] = replace(bars[0], received_at=cutoff+timedelta(seconds=1))
    with pytest.raises(ValueError,match="receipt|received"):
        engine(bars,issued_at=cutoff)

def test_receipt_cutoff_tracks_all_inputs():
    bars = series(0.0001)
    cutoff = bars[-1].received_at+timedelta(seconds=1)
    bars[0] = replace(bars[0],received_at=cutoff)
    assert all(f.data_received_cutoff_at == cutoff for f in forecast_baselines(bars,issued_at=cutoff))

@pytest.mark.parametrize("kind",["duplicate","open","mixed","reverse"])
def test_bad_fx_series_rejected(kind):
    bars = series(0.0001)
    if kind == "duplicate": bars.insert(1,bars[0])
    elif kind == "open": bars[-1] = replace(bars[-1],is_closed=False)
    elif kind == "mixed": bars[-1] = replace(bars[-1],instrument="GBPUSD")
    else: bars.reverse()
    with pytest.raises(ValueError):
        run_research_cycle(bars,issued_at=T+timedelta(days=1))

def test_nonpositive_fx_price_rejected():
    bars = series(0)
    bars[0] = replace(bars[0],open=0,high=0,low=0,close=0)
    with pytest.raises(ValueError,match="positive"):
        forecast_baselines(bars,issued_at=bars[-1].received_at)
