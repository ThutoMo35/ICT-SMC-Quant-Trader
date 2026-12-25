from datetime import datetime, timedelta, timezone

import pytest

from ict_smc_quant.portfolio_metrics import (
    AccountPortfolioSnapshot,
    PortfolioEquityPoint,
    aggregate_exposure,
    portfolio_metrics,
)


T0 = datetime(2026, 1, 1, tzinfo=timezone.utc)


def account(account_id="a", **overrides):
    values = dict(
        observed_at_utc=T0, account_id=account_id, currency="USD",
        equity=1000.0, balance=980.0, margin_used=100.0, free_margin=800.0,
        gross_exposure=2000.0, net_exposure=500.0, open_risk=20.0,
        instrument_exposure=(("BTCUSDT", 1200.0), ("ETHUSDT", 800.0)),
        strategy_exposure=(("ict-baseline-v1", 2000.0),),
    )
    values.update(overrides)
    return AccountPortfolioSnapshot(**values)


def test_portfolio_equity_metrics_calculate_returns_and_drawdown():
    points = [
        PortfolioEquityPoint(T0 + timedelta(days=i), value)
        for i, value in enumerate((1000, 1100, 990, 1150))
    ]
    result = portfolio_metrics(points, periods_per_year=365)
    assert result.observations == 4
    assert result.start_equity == 1000
    assert result.end_equity == 1150
    assert result.net_profit == 150
    assert result.total_return == pytest.approx(0.15)
    assert result.max_drawdown == pytest.approx(110)
    assert result.max_drawdown_pct == pytest.approx(0.1)
    assert result.positive_periods == 2
    assert result.negative_periods == 1
    assert result.annualized_volatility is not None


def test_equity_metrics_sort_unsorted_points():
    points = [
        PortfolioEquityPoint(T0 + timedelta(days=1), 1010),
        PortfolioEquityPoint(T0, 1000),
    ]
    assert portfolio_metrics(points).total_return == pytest.approx(0.01)


def test_equity_metrics_reject_duplicate_or_irregular_timestamps():
    duplicate = [PortfolioEquityPoint(T0, 100), PortfolioEquityPoint(T0, 101)]
    with pytest.raises(ValueError, match="duplicate"):
        portfolio_metrics(duplicate)
    irregular = [
        PortfolioEquityPoint(T0, 100),
        PortfolioEquityPoint(T0 + timedelta(days=1), 101),
        PortfolioEquityPoint(T0 + timedelta(days=3), 102),
    ]
    with pytest.raises(ValueError, match="equally spaced"):
        portfolio_metrics(irregular)


def test_exposure_aggregates_same_currency_accounts_and_concentration():
    result = aggregate_exposure([
        account("a"),
        account("b", equity=3000, balance=2950, margin_used=300,
                free_margin=2500, gross_exposure=6000, net_exposure=-1000,
                open_risk=60, instrument_exposure=(("BTCUSDT", 3000.0),),
                strategy_exposure=(("ict-baseline-v1", 6000.0),)),
    ])
    assert result.account_count == 2
    assert result.total_equity == 4000
    assert result.gross_exposure == 8000
    assert result.net_exposure == -500
    assert result.gross_leverage == pytest.approx(2.0)
    assert result.open_risk_pct_equity == pytest.approx(0.02)
    assert result.instrument_exposure_hhi is not None
    assert result.account_equity_hhi == pytest.approx(0.625)


def test_exposure_rejects_mixed_currencies():
    with pytest.raises(ValueError, match="mixed-currency"):
        aggregate_exposure([account("a"), account("b", currency="EUR")])


def test_exposure_rejects_misaligned_or_duplicate_accounts():
    with pytest.raises(ValueError, match="identical UTC timestamp"):
        aggregate_exposure([
            account("a"),
            account("b", observed_at_utc=T0 + timedelta(seconds=1)),
        ])
    with pytest.raises(ValueError, match="duplicate account"):
        aggregate_exposure([account("a"), account("a")])


def test_exposure_rejects_invalid_numbers_and_naive_timestamps():
    with pytest.raises(ValueError, match="finite"):
        account(gross_exposure=float("nan"))
    with pytest.raises(ValueError, match="timezone-aware"):
        account(observed_at_utc=datetime(2026, 1, 1))


def test_exposure_marks_missing_attribution_as_unavailable():
    result = aggregate_exposure([
        account("a", instrument_exposure=(), strategy_exposure=()),
    ])
    assert result.instrument_exposure_hhi is None
    assert result.strategy_exposure_hhi is None
    assert result.instrument_attribution_accounts == 0
