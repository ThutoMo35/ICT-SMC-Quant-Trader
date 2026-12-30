from datetime import date, timedelta
import pytest
from ict_smc_quant.broker_policy import (
    BrokerRule, BrokerTermsProfile, Permission, TermsEvidence,
    assess_activity, arbitrage_gate,
)
from ict_smc_quant.risk_metrics import (
    ClosedTrade, build_trade_plan, performance_metrics, probability_of_ruin,
)


def profile(permission=Permission.PERMITTED, checked=None):
    evidence = TermsEvidence("Client agreement", "https://broker.example/terms",
                             checked or date.today())
    return BrokerTermsProfile("Example", "Example Ltd", "Regulator", "Raw",
                              "agency", {"arbitrage": BrokerRule("arbitrage", permission, evidence)})


def test_arbitrage_unknown_fails_closed():
    p = BrokerTermsProfile("Example", "Entity", "Regulator", "Raw", "unknown")
    assert not arbitrage_gate(p).allowed


def test_arbitrage_requires_fresh_affirmative_rule():
    assert arbitrage_gate(profile()).allowed
    assert not arbitrage_gate(profile(Permission.RESTRICTED)).allowed
    assert not arbitrage_gate(profile(checked=date.today()-timedelta(days=120))).allowed


def test_terms_evidence_requires_http_url():
    with pytest.raises(ValueError):
        TermsEvidence("Terms", "file:///tmp/terms", date.today())


def test_net_metrics_include_all_costs():
    trades = [ClosedTrade(100, commission=2, swap=1, funding=1, spread_cost=3, slippage=2),
              ClosedTrade(-50, commission=2)]
    m = performance_metrics(trades, 1000)
    assert m.net_pnl == pytest.approx(39)
    assert m.total_costs == pytest.approx(11)
    assert m.trade_count == 2
    assert m.win_rate == pytest.approx(0.5)


def test_ruin_bootstrap_deterministic():
    trades = [ClosedTrade(-100), ClosedTrade(150)]
    a = probability_of_ruin(trades, 1000, 500, 100, 500, 7)
    b = probability_of_ruin(trades, 1000, 500, 100, 500, 7)
    assert a == b
    assert 0 <= a <= 1


def test_trade_plan_long_and_short():
    long = build_trade_plan(direction="long", entry=100, structural_invalidation=98,
                            atr=1, account_equity=10000, risk_fraction=.01,
                            target_r=2, round_trip_cost_per_unit=.1)
    assert long.stop_loss < long.entry < long.take_profit
    assert long.reward_risk > 0
    assert long.break_even_trigger > long.entry
    short = build_trade_plan(direction="short", entry=100, structural_invalidation=102,
                             atr=1, account_equity=10000, risk_fraction=.01)
    assert short.take_profit < short.entry < short.stop_loss


def test_trade_plan_rejects_bad_structure():
    with pytest.raises(ValueError):
        build_trade_plan(direction="long", entry=100, structural_invalidation=101,
                         atr=1, account_equity=10000, risk_fraction=.01)


@pytest.mark.parametrize("equity,barrier", [
    (float("nan"), 500), (1000, float("nan")), (float("inf"), 500),
    (True, 0), (1000, True), ("1000", 500), (1000, -1), (0, 0),
])
def test_ruin_rejects_invalid_equity_before_simulation(equity, barrier):
    with pytest.raises(ValueError):
        probability_of_ruin([ClosedTrade(-10)], equity, barrier, 1, 1)


@pytest.mark.parametrize("trade", [
    ClosedTrade(float("nan")), ClosedTrade(float("inf")),
    ClosedTrade(100, commission=float("nan")), ClosedTrade(True),
    ClosedTrade(100, swap="1"), ClosedTrade(1e308, swap=-1e308),
])
def test_ruin_rejects_nonfinite_or_nonnumeric_trade_components(trade):
    with pytest.raises(ValueError):
        probability_of_ruin([trade], 1000, 500, 1, 1)


def test_ruin_rejects_unrepresentable_path_and_invalid_compute_budget():
    with pytest.raises(ValueError):
        probability_of_ruin([ClosedTrade(1e308)], 1e308, 500, 1, 1)
    for kwargs in ({"horizon_trades": True}, {"simulations": 2.5},
                   {"simulations": 20001}, {"horizon_trades": 10001},
                   {"horizon_trades": 10000, "simulations": 20000},
                   {"seed": True}, {"seed": -1}):
        with pytest.raises(ValueError):
            probability_of_ruin([ClosedTrade(-1)], 1000, 500, **kwargs)


def test_ruin_barrier_uses_net_cost_and_touch_counts():
    # Gross loss alone misses the barrier. Net costs reach it exactly.
    assert probability_of_ruin([ClosedTrade(-90, commission=10)], 1000, 900, 1, 10) == 1.
    assert probability_of_ruin([ClosedTrade(1)], 1000, 900, 10, 10) == 0.
