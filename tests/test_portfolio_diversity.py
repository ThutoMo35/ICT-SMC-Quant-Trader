from ict_smc_quant.portfolio_diversity import (
    OpenPositionRisk, StrategyDescriptor, account_heat, portfolio_diversity,
    strategy_health,
)


def descriptors():
    return [
        StrategyDescriptor("s1", "BTCUSDT", "15m", "ict-breakout"),
        StrategyDescriptor("s2", "ETHUSDT", "1h", "ict-reversal"),
        StrategyDescriptor("s3", "XAUUSD", "4h", "trend"),
    ]


def test_diversity_uses_aligned_return_history_and_reports_correlations():
    times = [f"2026-01-{i:02d}T00:00:00Z" for i in range(1, 31)]
    a = {t: float(i) / 100 for i, t in enumerate(times)}
    b = {t: float(i) / 100 for i, t in enumerate(times)}
    c = {t: (-1.0 if i % 2 else 1.0) * 0.01 for i, t in enumerate(times)}
    result = portfolio_diversity(
        {"s1": a, "s2": b, "s3": c}, descriptors()
    )
    assert result.aligned_periods == 30
    assert result.correlation_matrix["s1"]["s2"] == 1.0
    assert result.maximum_absolute_correlation == 1.0
    assert result.diversity_score is not None
    assert result.grade in {"A", "B", "C", "D", "E"}
    assert any("Highly correlated" in warning for warning in result.warnings)


def test_diversity_withholds_grade_when_history_is_short():
    result = portfolio_diversity(
        {"s1": {"t1": 0.1}, "s2": {"t1": 0.2}},
        descriptors()[:2], minimum_aligned_periods=20
    )
    assert result.diversity_score is None
    assert result.grade is None


def test_diversity_does_not_zero_fill_missing_timestamps():
    result = portfolio_diversity(
        {"s1": {"a": 0.1, "b": 0.2}, "s2": {"b": 0.1, "c": 0.2}},
        descriptors()[:2], minimum_aligned_periods=2
    )
    assert result.aligned_periods == 1
    assert result.correlation_matrix["s1"]["s2"] is None


def test_diversity_requires_matching_descriptors_and_return_series():
    try:
        portfolio_diversity({"s1": {"t": 0.1}}, descriptors()[:2])
        assert False, "expected mismatch to fail"
    except ValueError as exc:
        assert "IDs must match" in str(exc)


def test_account_heat_sums_open_risk_and_flags_duplicate_instrument():
    result = account_heat([
        OpenPositionRisk("p1", "s1", "BTCUSDT", 25),
        OpenPositionRisk("p2", "s2", "BTCUSDT", 15),
        OpenPositionRisk("p3", "s2", "ETHUSDT", 10),
    ], equity=1000, configured_heat_limit_pct=4.0)
    assert result.total_open_risk == 50
    assert result.account_heat_pct == 5
    assert result.exceeds_configured_limit is True
    assert result.duplicate_instrument_positions == ("BTCUSDT",)
    assert result.risk_by_strategy == {"s1": 25, "s2": 25}


def test_account_heat_rejects_duplicate_position_ids_and_bad_equity():
    try:
        account_heat([
            OpenPositionRisk("p1", "s1", "BTC", 10),
            OpenPositionRisk("p1", "s2", "ETH", 10),
        ], equity=1000)
        assert False, "expected duplicate ID to fail"
    except ValueError as exc:
        assert "unique" in str(exc)
    try:
        account_heat([], equity=0)
        assert False, "expected invalid equity to fail"
    except ValueError as exc:
        assert "positive" in str(exc)


def test_strategy_health_requires_sample_then_flags_decay():
    baseline = [1.0] * 40
    too_few = strategy_health("s1", baseline, [-0.1] * 5)
    assert too_few.status == "INSUFFICIENT_DATA"
    weak = strategy_health("s1", baseline, [0.2] * 20)
    assert weak.status == "WEAKENING"
    assert weak.warning is not None
    negative = strategy_health("s1", baseline, [-0.1] * 20)
    assert negative.status == "NEGATIVE_EXPECTANCY"


def test_strategy_health_holds_without_material_deterioration():
    result = strategy_health("s1", [0.5] * 30, [0.45] * 20)
    assert result.status == "HOLDING"
