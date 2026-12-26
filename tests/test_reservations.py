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
