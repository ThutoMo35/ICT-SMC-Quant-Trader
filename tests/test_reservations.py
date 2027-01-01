from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from test_risk_boundary import S,P,L,T
from ict_smc_quant.reservations import ReservationBook
import pytest

def test_atomic_limit():
    book=ReservationBook(S,replace(L,daily_loss_fraction=.002))
    with ThreadPoolExecutor(max_workers=8) as pool:
        results=list(pool.map(lambda i:book.reserve(str(i),P,T),range(20)))
    assert results.count(())==1
    assert book.snapshot.reserved_loss==11

def test_lifecycle():
    book=ReservationBook(S,L)
    assert book.reserve("a",P,T)==()
    assert book.reserve("a",P,T)==("duplicate_order",)
    book.transition("a","cancelled")
    assert book.snapshot==S
    with pytest.raises(ValueError): book.transition("a","filled")
    assert book.reserve("b",P,T)==()
    assert book.fill("b", T, P.entry) == ()
    assert book.snapshot.reserved_loss==11


def test_entry_cost_cannot_be_lost_on_mark_or_settlement():
    book = ReservationBook(S, L)
    assert book.reserve("a", P, T) == ()
    for bad in (-1, True, float("nan"), float("inf")):
        with pytest.raises(ValueError, match="invalid entry cost"):
            book.fill("a", T, P.entry, entry_cost=bad)
    assert book.fill("a", T, P.entry, entry_cost=3) == ()
    assert book.marked_snapshot.equity == 9997 and book.marked_snapshot.free_margin == 9897
    assert book.marked_snapshot.equity - book.marked_snapshot.reserved_loss == 10000 - 13
    with pytest.raises(ValueError, match="invalid settlement"):
        book.settle("a", T, P.entry, 2)
    with pytest.raises(ValueError, match="invalid open position mark"):
        book.mark("a", T, P.entry, 2)
    assert book.snapshot.kill_switch and book.snapshot.reserved_loss == 13
    assert book.settle("a", T, P.entry, 3) == -3
    assert book.marked_snapshot == book.snapshot == replace(S, equity=9997, free_margin=9997, kill_switch=True)


def test_post_loss_sizing_ceiling_applies_to_reservations_and_pending_fills():
    book = ReservationBook(S, L)
    series = ('X', 'SIM')
    assert book.reserve('loser', P, T, series=series) == ()
    assert book.fill('loser', T, P.entry) == ()
    larger = replace(P, quantity=P.quantity * 2)
    # It fits the normal limits but must not enter after a loss.
    assert book.reserve('pending_larger', larger, T, series=series) == ()
    assert book.settle('loser', T, P.stop, 1) == -11
    assert book.fill('pending_larger', T, P.entry) == ('post_loss_size_increase',)
    assert book.reserve('larger_other', larger, T, series=('Y', 'SIM')) == ('post_loss_size_increase',)
    assert book.reserve('larger_same', larger, T, series=series) == ('post_loss_size_increase',)
    assert book.reserve('smaller', replace(P, quantity=P.quantity / 2), T, series=series) == ()
    assert book.reserve('same_size', P, T, series=series) == ()


def test_post_loss_unknown_restart_history_blocks_new_risk():
    book = ReservationBook(replace(S, equity=9999), L)
    assert book.reserve('new', P, T) == ('post_loss_history_required',)


def test_post_loss_ceiling_cannot_be_reset_by_a_win_or_missing_series():
    book = ReservationBook(S, L)
    series = ('X', 'SIM')
    assert book.reserve('loss', P, T, series=series) == ()
    assert book.fill('loss', T, P.entry) == ()
    book.settle('loss', T, P.stop, 1)
    assert book.reserve('win', P, T, series=series) == ()
    assert book.fill('win', T, P.entry) == ()
    book.settle('win', T, 103, 1)
    assert book.reserve('larger_after_win', replace(P, quantity=11), T, series=series) == ('post_loss_size_increase',)
    assert book.reserve('unscoped', P, T) == ('post_loss_series_required',)


def test_verified_midnight_rollover_resets_only_daily_baseline():
    from datetime import timedelta
    start= T.replace(hour=23, minute=59, second=50)
    midnight = start + timedelta(seconds=10)
    book=ReservationBook(replace(S, observed_at=start),replace(L,daily_loss_fraction=.002))
    series=("X","SIM")
    assert book.reserve("loss",P,start,series=series)==()
    assert book.fill("loss",start,P.entry)==()
    assert book.settle("loss",start+timedelta(seconds=1),P.stop,1)==-11
    assert book.reserve("same-day",P,start+timedelta(seconds=2),series=series)==("daily_loss",)
    assert book.reserve("no-boundary",P,midnight,series=series)==("day_baseline_unverified",)
    observed=replace(book.snapshot,observed_at=midnight)
    assert book.rollover_day(observed,midnight)=={
        "previous_day":start.date().isoformat(),"risk_day_utc":midnight.date().isoformat(),"daily_start_equity":9989}
    assert book.snapshot.daily_start_equity==9989
    assert book.snapshot.peak_equity==10000
    assert book.reserve("new-day",P,midnight,series=series)==()
    book.transition("new-day","cancelled")
    assert book.reserve("increase",replace(P,quantity=11),midnight,series=series)==("post_loss_size_increase",)
    with pytest.raises(ValueError): book.rollover_day(observed,midnight)


@pytest.mark.parametrize("kind", ["late","skipped","wrong_account","cash_change","unknown_history","pending","filled","halted","stale","future"])
def test_day_rollover_fails_closed_and_preserves_state(kind):
    from datetime import timedelta
    start=T.replace(hour=23,minute=59,second=50);midnight=start+timedelta(seconds=10)
    s=replace(S,observed_at=start)
    if kind=="unknown_history": s=replace(s,equity=9999,free_margin=9999)
    b=ReservationBook(s,L)
    if kind in ("pending","filled"):
        assert b.reserve("open",P,start)==()
        if kind=="filled": assert b.fill("open",start,P.entry)==()
    if kind=="halted": b.halt()
    now=midnight
    if kind=="late": now+=timedelta(seconds=1)
    if kind=="skipped": now+=timedelta(days=1)
    obs=replace(b.snapshot,observed_at=now)
    if kind=="wrong_account": obs=replace(obs,account="other")
    if kind=="cash_change": obs=replace(obs,equity=12000,free_margin=12000)
    if kind=="stale": obs=replace(obs,observed_at=now-timedelta(seconds=1))
    if kind=="future": obs=replace(obs,observed_at=now+timedelta(seconds=1))
    before=b.snapshot
    with pytest.raises(ValueError): b.rollover_day(obs,now)
    assert b.snapshot==before
    assert b.reserve("after",P,now)==("day_baseline_unverified",)


def test_freshness_renewal_never_establishes_new_day():
    from datetime import timedelta
    now=T+timedelta(days=30)
    b=ReservationBook(S,L,account_source=lambda:replace(S,observed_at=now))
    b.reconcile(now)
    assert b.reserve("later",P,now)==("day_baseline_unverified",)
    assert b.snapshot.daily_start_equity==S.daily_start_equity


def test_day_rollover_retains_lifetime_drawdown_and_protective_exits():
    from datetime import timedelta
    start=T.replace(hour=23,minute=59,second=50);midnight=start+timedelta(seconds=10)
    b=ReservationBook(replace(S,observed_at=start),replace(L,drawdown_fraction=.015))
    assert b.reserve("open",P,start)==()
    assert b.fill("open",start,P.entry)==()
    # Simulated overnight exits remain allowed even without new-day entry evidence.
    assert b.settle("open",midnight,80)==-200
    assert b.reserve("future",P,midnight)==("day_baseline_unverified",)
    with pytest.raises(ValueError):
        b.rollover_day(replace(b.snapshot,observed_at=midnight),midnight)
    # Independently, a clean pre-midnight loss keeps lifetime drawdown.
    b=ReservationBook(replace(S,observed_at=start),replace(L,drawdown_fraction=.015))
    assert b.reserve("open",P,start)==()
    assert b.fill("open",start,P.entry)==()
    assert b.settle("open",start+timedelta(seconds=1),80)==-200
    b.rollover_day(replace(b.snapshot,observed_at=midnight),midnight)
    assert b.snapshot.daily_start_equity==9800 and b.snapshot.peak_equity==10000
    assert b.reserve("drawdown",P,midnight)==("drawdown",)
