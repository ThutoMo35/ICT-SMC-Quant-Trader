import pytest

from ict_smc_quant.market_theory import (
    almgren_chriss_schedule,
    liquidity_diagnostics,
    order_flow_diagnostics,
    retail_disposition,
    square_root_market_impact,
    theory_catalogue,
)


def test_retail_closed_trade_proxy_is_explicitly_not_canonical_pgr_plr():
    result = retail_disposition([100, 100, 100, 100], [110, 90, 105, 95])
    assert result.closed_trades == 4
    assert result.profitable_trades == 2
    assert result.losing_trades == 2
    assert result.disposition_spread == 0
    assert "not_canonical" in result.interpretation


def test_retail_rejects_misaligned_and_nonpositive_prices():
    with pytest.raises(ValueError):
        retail_disposition([100], [100, 101])
    with pytest.raises(ValueError):
        retail_disposition([0], [101])


def test_kyle_lambda_estimates_signed_flow_price_slope():
    flow = [-2, -1, 1, 2]
    changes = [-4, -2, 2, 4]
    result = order_flow_diagnostics(changes, flow)
    assert result.kyle_lambda == pytest.approx(2)
    assert result.kyle_r_squared == pytest.approx(1)
    assert result.normalized_imbalance == 0


def test_kyle_lambda_is_undefined_for_constant_flow():
    result = order_flow_diagnostics([1, 2, 3], [5, 5, 5])
    assert result.kyle_lambda is None
    assert result.kyle_r_squared is None


def test_amihud_illiquidity_excludes_zero_volume_rows_and_reports_them():
    result = liquidity_diagnostics([0.01, -0.02, 0.03], [100, 0, 300])
    assert result.observations == 3
    assert result.zero_volume_observations == 1
    assert result.mean_amihud_illiquidity == pytest.approx((0.0001 + 0.0001) / 2)


def test_square_root_impact_scales_with_sqrt_participation():
    result = square_root_market_impact(
        order_notional=25, average_daily_notional=100, volatility=0.02, coefficient=0.5
    )
    assert result.participation_fraction == pytest.approx(0.25)
    assert result.impact_fraction == pytest.approx(0.005)


def test_square_root_impact_rejects_invalid_inputs():
    with pytest.raises(ValueError):
        square_root_market_impact(
            order_notional=10, average_daily_notional=0, volatility=0.02, coefficient=0.5
        )


def test_almgren_chriss_zero_risk_aversion_is_even_schedule():
    result = almgren_chriss_schedule(quantity=100, horizon=4)
    assert result.slices == pytest.approx((25, 25, 25, 25))
    assert sum(result.slices) == pytest.approx(100)


def test_almgren_chriss_positive_risk_aversion_is_front_loaded():
    result = almgren_chriss_schedule(quantity=100, horizon=4, risk_aversion=2)
    assert result.slices[0] > result.slices[-1]
    assert sum(result.slices) == pytest.approx(100)


def test_theory_catalogue_covers_retail_institutional_and_shared_models():
    result = theory_catalogue()
    assert {"retail", "institutional", "shared_quantitative"} <= set(result)
    names = {item["name"] for group in result.values() for item in group}
    assert {"Kyle lambda", "Almgren-Chriss", "Prospect theory",
            "Kelly criterion", "Multiple-testing / false-discovery control"} <= names
