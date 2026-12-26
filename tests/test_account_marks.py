from dataclasses import replace
from test_execution_safety import at, tick, setup_engine
from test_risk_boundary import T, S, L, P
from ict_smc_quant.reservations import ReservationBook
from ict_smc_quant.execution_engine import ExecutionEngine, Intent


def test_open_loss_restricts_other_engine_and_settles_once():
    b, e, i = setup_engine(cost=1)
    tick(e, 1, 99.9, 100)
    tick(e, 2, 99.5, 99.6)
    cash, risk = b.snapshot, b.marked_snapshot
    assert cash.equity == 10000
    assert risk.equity == 9994 and risk.free_margin == 9894
    assert risk.gross_notional == 995 and risk.reserved_loss == 5
    assert risk.equity - risk.reserved_loss == cash.equity - cash.reserved_loss
    other = ExecutionEngine(b, "Y", "SIM")
    intent = replace(i, instrument="Y", order_id="b", submitted_at=at(2),
                     proposal=replace(P, required_margin=9895))
    assert other.submit(intent, at(2)) == ("margin",)
    tick(e, 3, 98, 98.1)
    assert b.marked_snapshot == b.snapshot
    assert b.snapshot.equity == 9979


def test_short_uses_ask_and_profits_do_not_inflate_margin():
    b, e, _ = setup_engine(replace(P, side="sell", stop=101))
    tick(e, 1, 100, 100.1)
    tick(e, 2, 100.3, 100.5)
    assert b.marked_snapshot.equity == 9995
    assert b.marked_snapshot.gross_notional == 1005
    tick(e, 3, 98.9, 99)
    assert b.marked_snapshot.equity == 10010
    assert b.marked_snapshot.free_margin == 9900
    tick(e, 4, 99.9, 100)
    assert b.marked_snapshot.peak_equity == 10010


def test_marked_peak_blocks_additional_drawdown():
    b = ReservationBook(S, replace(L, drawdown_fraction=.003))
    e = ExecutionEngine(b, "X", "SIM")
    i = Intent("a", P, "X", "SIM", "v", "id", "limit", 102, T, at(10))
    assert e.submit(i, T) == ()
    tick(e, 1, 99.9, 100)
    tick(e, 2, 101, 101.1)
    tick(e, 3, 99.9, 100)
    assert "drawdown" in b.reserve("b", P, at(3))


def test_reconciliation_cannot_refresh_another_series_mark():
    observations = []
    b = ReservationBook(S, L, account_source=observations.pop)
    assert b.reserve("a", P, T) == ()
    assert b.fill("a", at(1), 100) == ()
    b.mark("a", at(1), 99.5, 0)
    observations.append(replace(b.snapshot, observed_at=at(7)))
    b.reconcile(at(7))
    assert b.reserve("b", P, at(7)) == ("stale_position_mark",)
    b.mark("a", at(7), 99.5, 0)
    assert b.reserve("b", P, at(7)) == ()


def test_bad_observation_latches_halt_and_preserves_exits():
    for bad in (S, replace(S, observed_at=at(9)), replace(S, account="other", observed_at=at(2)),
                replace(S, equity=11000, observed_at=at(2))):
        b = ReservationBook(S, L, account_source=lambda: bad)
        assert b.reserve("a", P, T) == ()
        assert b.fill("a", at(1), 100) == ()
        try:
            b.reconcile(at(2))
        except ValueError:
            pass
        else:
            raise AssertionError("unreconciled observation")
        assert b.snapshot.kill_switch
        assert b.snapshot.observed_at == T
        assert b.settle("a", at(3), 99) == -10


def test_reconciliation_does_not_erase_previous_loss():
    b = ReservationBook(S, L, account_source=lambda: replace(
        S, observed_at=at(10), equity=9800, free_margin=9800))
    assert b.reserve("a", P, T) == ()
    assert b.fill("a", at(1), 100) == ()
    b.settle("a", at(2), 80)
    b.reconcile(at(10))
    assert "daily_loss" in b.reserve("b", P, at(10))


def test_renewal_blocks_new_risk_while_reader_is_busy():
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event
    reading = Event()
    release = Event()

    def source():
        reading.set()
        assert release.wait(timeout=5)
        return replace(S, observed_at=at(2))

    b = ReservationBook(S, L, account_source=source)
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(b.reconcile, at(2))
        try:
            assert reading.wait(timeout=5)
            assert b.reserve("a", P, at(2)) == ("account_renewal_pending",)
        finally:
            release.set()
        future.result(timeout=5)
    assert b.reserve("a", P, at(2)) == ()
