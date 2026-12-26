from datetime import timedelta
from dataclasses import replace
from ict_smc_quant.reservations import ReservationBook
from test_risk_boundary import S,P,L,T
from ict_smc_quant.execution_engine import ExecutionEngine,Intent
from ict_smc_quant.order_simulation import Quote
def test_lifecycle():
    e=ExecutionEngine(ReservationBook(S,L),"X","SIM")
    i=Intent("a",P,"X","SIM","v1","e1","limit",102,T,T+timedelta(seconds=5))
    assert e.submit(i,T)==()
    e.on_quote(Quote(T+timedelta(seconds=1),99.9,100),instrument="X",venue="SIM")
    e.on_quote(Quote(T+timedelta(seconds=2),98,98.1),instrument="X",venue="SIM")
    assert [x.state for x in e.events]==["pending","hypothetical_fill","stop_exit"]
    assert e.events[-1].price==98

def test_account_wide_reservations():
    book=ReservationBook(S,replace(L,daily_loss_fraction=.002))
    a=ExecutionEngine(book,"X","SIM")
    b=ExecutionEngine(book,"Y","SIM")
    i=Intent("a",P,"X","SIM","v1","e1","limit",102,T,T+timedelta(seconds=5))
    assert a.submit(i,T)==()
    assert "daily_loss" in b.submit(replace(i,order_id="b",instrument="Y"),T)
    assert b.submit(replace(i,instrument="Y"),T)==("duplicate_order",)
    a.on_quote(Quote(T+timedelta(seconds=5),99.9,100),instrument="X",venue="SIM")
    assert b.submit(replace(i,order_id="c",instrument="Y",submitted_at=T+timedelta(seconds=5),expires_at=T+timedelta(seconds=10)),T+timedelta(seconds=5))==()
