from dataclasses import replace
from datetime import timedelta

from ict_smc_quant.execution_engine import ExecutionEngine, Intent
from ict_smc_quant.order_simulation import Quote
from ict_smc_quant.reservations import ReservationBook
from test_risk_boundary import S, P, L, T


def at(seconds):
    return T + timedelta(seconds=seconds)


def setup_engine(proposal=P, kind="limit", cost=0, **options):
    book = ReservationBook(S, L)
    engine = ExecutionEngine(book, "X", "SIM", max_spread=.2, round_trip_cost=cost)
    target = 102 if proposal.side == "buy" else 98
    intent = Intent("a", proposal, "X", "SIM", "v1", "e1", kind, target, T, at(30), **options)
    assert engine.submit(intent, T) == ()
    return book, engine, intent


def tick(engine, t, bid, ask):
    engine.on_quote(Quote(at(t), bid, ask), instrument="X", venue="SIM")


def test_gap_loss_blocks_new_orders_and_releases_risk():
    b, e, i = setup_engine()
    tick(e, 1, 99.9, 100)
    tick(e, 2, 80, 80.1)
    assert e.events[-1].net_pnl == -200
    assert b.snapshot == replace(S, equity=9800, free_margin=9800)
    assert "daily_loss" in e.submit(replace(i, order_id="b", submitted_at=at(2)), at(2))
    try:
        b.settle("a", at(3), 100)
    except ValueError:
        pass
    else:
        raise AssertionError("double settlement")
    assert b.snapshot.equity == 9800


def test_stale_authorization_cannot_fill():
    b, e, _ = setup_engine()
    tick(e, 6, 99.9, 100)
    assert e.events[-1].reasons == ("stale_snapshot",)
    assert b.snapshot == S


def test_kill_blocks_fill_but_not_late_protective_exit():
    b, e, _ = setup_engine()
    b.halt()
    tick(e, 1, 99.9, 100)
    assert e.events[-1].reasons == ("unhealthy_or_killed",)
    assert b.snapshot.reserved_loss == 0
    b, e, _ = setup_engine()
    tick(e, 1, 99.9, 100)
    b.halt()
    tick(e, 10, 98, 99)
    assert b.snapshot.equity == 9980
    assert b.snapshot.kill_switch


def test_exit_before_pending_fill_on_same_quote():
    b, e, i = setup_engine()
    tick(e, 1, 99.9, 100)
    second = replace(i, order_id="b", proposal=replace(P, entry=81, stop=79), submitted_at=at(1))
    assert e.submit(second, at(1)) == ()
    tick(e, 2, 80, 80.1)
    assert "daily_loss" in e.events[-1].reasons
    assert b.snapshot.reserved_loss == 0


def test_limit_improvement_spread_and_net_cost():
    b, e, _ = setup_engine(cost=1)
    tick(e, 1, 99.01, 100)
    assert e.events[-1].state == "pending"
    tick(e, 2, 99.4, 99.5)
    assert e.events[-1].price == 99.5
    tick(e, 3, 102.5, 102.6)
    assert e.events[-1].net_pnl == 24
    assert b.snapshot == replace(S, equity=10024, peak_equity=10024, free_margin=10024)


def test_market_reprice_and_excess_risk():
    b, e, _ = setup_engine(kind="market")
    tick(e, 1, 100.4, 100.5)
    assert e.events[-1].price == 100.5
    assert b.snapshot.reserved_loss == 16
    b, e, _ = setup_engine(replace(P, quantity=40), kind="market")
    tick(e, 1, 100.4, 100.5)
    assert "trade_risk" in e.events[-1].reasons
    assert b.snapshot == S


def test_short_trail_never_loosens_and_gap_uses_ask():
    b, e, _ = setup_engine(replace(P, side="sell", stop=101), trailing_distance=.5)
    tick(e, 1, 100, 100.1)
    tick(e, 2, 98.9, 99)
    assert e.events[-1].price == 99.5
    tick(e, 3, 99.1, 99.2)
    assert e.events[-1].price == 99.5
    tick(e, 4, 100.4, 100.5)
    assert e.events[-1].net_pnl == -5
    assert b.snapshot.equity == 9995


def test_breakeven_and_manual_cancellation():
    b, e, _ = setup_engine(breakeven_after=.5)
    tick(e, 1, 99.9, 100)
    tick(e, 2, 100.5, 100.6)
    assert e.events[-1].state == "stop_updated"
    tick(e, 3, 100, 100.1)
    assert b.snapshot == S
    b, e, _ = setup_engine()
    e.cancel("a", at(1))
    tick(e, 2, 99.9, 100)
    assert e.events[-1].state == "cancelled"
    assert b.snapshot == S


def test_spread_boundary_across_simulators():
    from ict_smc_quant.order_simulation import simulate_limit
    b, e, i = setup_engine()
    quote = Quote(at(1), 99.8, 100)
    assert simulate_limit([quote], side="buy", limit=100, submitted_at=T,
                          expires_at=i.expires_at, stop=99, target=102,
                          max_spread=.2) == ("hypothetical_touch", 100)
    tick(e, 1, quote.bid, quote.ask)
    assert e.events[-1].state == "hypothetical_fill"
    assert b.snapshot.reserved_loss == 11


def test_account_clock_rejects_backdated_order_across_instruments():
    b, e, i = setup_engine()
    tick(e, 2, 100.1, 100.2)
    other = ExecutionEngine(b, "Y", "SIM")
    old = replace(i, order_id="other", instrument="Y", submitted_at=at(1))
    assert other.submit(old, at(1)) == ("invalid_clock",)
    assert b.snapshot.reserved_loss == 11


def test_fill_reprices_margin_and_rejects_insufficient_funds():
    b, e, _ = setup_engine(replace(P, required_margin=9990), kind="market")
    tick(e, 1, 100.4, 100.5)
    assert "margin" in e.events[-1].reasons
    assert b.snapshot == S
