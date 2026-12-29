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


def test_trailing_waits_for_initial_risk_and_steps_without_loosening():
    b,e,_=setup_engine(trailing_distance=.5,trailing_step=.2)
    tick(e,1,99.9,100)
    tick(e,2,100.9,101.0)
    assert e.events[-1].state=="hypothetical_fill" # < 1 initial R
    tick(e,3,101.0,101.1)
    assert e.events[-1].price==100.5
    n=len(e.events)
    tick(e,4,101.1,101.2)
    assert len(e.events)==n # below min step
    tick(e,5,101.3,101.4)
    assert e.events[-1].price==100.8
    tick(e,6,100.9,101.0)
    assert e.events[-1].price==100.8 # no backwards movement


def test_wide_spread_prevents_ratchet_but_existing_stop_always_works():
    b,e,_=setup_engine(trailing_distance=.5,breakeven_after=.5)
    tick(e,1,99.9,100)
    tick(e,2,101,102.0) # 1R move but spread exceeds .2
    assert e.events[-1].state=="hypothetical_fill"
    tick(e,3,101,101.1)
    assert e.events[-1].state=="stop_updated" and e.events[-1].price==100.5
    tick(e,4,100.1,101.0) # wide quote through existing trail
    assert e.events[-1].state=="stop_exit" and e.events[-1].price==100.1


def test_short_trailing_waits_and_uses_ask_then_gap():
    b,e,_=setup_engine(replace(P,side="sell",stop=101),trailing_distance=.5)
    tick(e,1,100,100.1)
    tick(e,2,98.9,99.1) # bid suggests 1R already; Ask does not
    assert e.events[-1].state=="hypothetical_fill"
    tick(e,3,98.9,99)
    assert e.events[-1].state=="stop_updated" and e.events[-1].price==99.5
    tick(e,4,99.4,100.1)
    assert e.events[-1].state=="stop_exit" and e.events[-1].price==100.1


def test_explicit_trailing_activation_and_no_target_change():
    b,e,_=setup_engine(trailing_distance=.25,trailing_activation=1.5)
    tick(e,1,99.9,100)
    tick(e,2,101,101.1)
    assert e.events[-1].state=="hypothetical_fill"
    tick(e,3,101.5,101.6)
    assert e.events[-1].price==101.25
    tick(e,4,102.3,102.4)
    assert e.events[-1].state=="target_exit" and e.events[-1].price==102


def test_unattached_trailing_controls_rejected():
    b,e,i=setup_engine()
    other=replace(i,order_id="b",trailing_activation=1)
    assert e.submit(other,T)==("invalid_protection",)
