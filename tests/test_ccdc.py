import math
import pytest
from ict_smc_quant.ccdc import (
    scan_pair, var_backtest, summarize_volatility_smile, symbol_discovery_report,
    summarize_central_tendency,
)


def test_central_tendency_measures_for_positive_values():
    result = summarize_central_tendency([1, 2, 2, 5], weights=[1, 1, 2, 1])
    assert result.arithmetic_mean == pytest.approx(2.5)
    assert result.median == 2
    assert result.modes == (2.0,)
    assert result.mode_frequency == 2
    assert result.geometric_mean == pytest.approx(20 ** .25)
    assert result.harmonic_mean == pytest.approx(4 / (1 + .5 + .5 + .2))
    assert result.weighted_mean == pytest.approx(12 / 5)
    assert result.trimmed_mean == pytest.approx(2.5)
    assert result.midrange == 3


def test_central_tendency_reports_multiple_modes_and_no_mode():
    assert summarize_central_tendency([1, 1, 2, 2]).modes == (1.0, 2.0)
    assert summarize_central_tendency([1, 2, 3]).modes == ()


def test_geometric_and_harmonic_means_are_undefined_for_nonpositive_spread():
    result = summarize_central_tendency([-2, 0, 2])
    assert result.geometric_mean is None
    assert result.harmonic_mean is None
    assert result.geometric_mean_status.startswith("undefined")
    assert result.harmonic_mean_status.startswith("undefined")


def test_central_tendency_rejects_invalid_values_weights_and_trim():
    with pytest.raises(ValueError):
        summarize_central_tendency([])
    with pytest.raises(ValueError):
        summarize_central_tendency([1, float("nan")])
    with pytest.raises(ValueError):
        summarize_central_tendency([1, 2], weights=[1])
    with pytest.raises(ValueError):
        summarize_central_tendency([1, 2], weights=[0, 0])
    with pytest.raises(ValueError):
        summarize_central_tendency([1, 2], trim_fraction=.5)


def test_pair_scanner_exposes_spread_central_tendency():
    a = [100*math.exp(i*.001+.01*math.sin(i/4)) for i in range(100)]
    b = [50*math.exp(.8*math.log(x/100)+.02*math.sin(i/5)) for i, x in enumerate(a)]
    result = scan_pair("A", "B", a, b)
    assert result.spread_central_tendency.count == result.observations
    assert result.spread_central_tendency.arithmetic_mean == pytest.approx(result.spread_mean)


def test_pair_scanner_rejects_bad_spread_weights():
    a = [100*math.exp(i*.001+.01*math.sin(i/4)) for i in range(100)]
    b = [50*math.exp(.8*math.log(x/100)+.02*math.sin(i/5)) for i, x in enumerate(a)]
    with pytest.raises(ValueError):
        scan_pair("A", "B", a, b, spread_weights=[1, 2])


def test_pair_scanner_returns_finite_diagnostics():
    a=[100*math.exp(i*.001+.01*math.sin(i/4)) for i in range(100)]
    b=[50*math.exp(.8*math.log(x/100)+.02*math.sin(i/5)) for i,x in enumerate(a)]
    r=scan_pair("A","B",a,b)
    assert r.observations==100 and -1<=r.correlation<=1
    assert math.isfinite(r.beta_b_on_a) and math.isfinite(r.spread_zscore)
    assert r.cointegration_screen in {"provisional_stationarity_support","not_established"}
    assert r.caveats


def test_pair_rejects_bad_alignment_prices_and_duplicate_symbols():
    with pytest.raises(ValueError): scan_pair("A","B",[1]*30,[1]*29)
    with pytest.raises(ValueError): scan_pair("A","B",[1]*29+[0],[1]*30)
    with pytest.raises(ValueError): scan_pair("A","A",[1+i for i in range(30)],[2+i for i in range(30)])


def test_var_kupiec_backtest_counts_exceptions():
    r=var_backtest([.1,.2,1.2,.1],[1.]*4,confidence=.99)
    assert r.breaches==1 and r.expected_breaches==pytest.approx(.04)
    assert 0<=r.kupiec_p_value<=1


def test_var_rejects_invalid_inputs():
    with pytest.raises(ValueError): var_backtest([],[])
    with pytest.raises(ValueError): var_backtest([1],[1],confidence=1)


def test_volatility_smile_detects_downside_skew():
    r=summarize_volatility_smile([80,90,100,110,120],[.35,.30,.25,.26,.27],spot=100)
    assert r.shape=="downside_skew_or_smirk" and r.downside_iv>r.atm_iv
    assert "Options-only" in r.note


def test_volatility_smile_rejects_short_chain():
    with pytest.raises(ValueError): summarize_volatility_smile([90,100],[.2,.3],spot=100)


def test_symbol_report_is_candidate_only():
    r=symbol_discovery_report()
    assert r["status"]=="candidate_universe_only_no_live_market_scan"
    assert len(r["mt5_candidates"])>=3 and len(r["binance_usdm_candidates"])>=3
