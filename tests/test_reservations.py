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
