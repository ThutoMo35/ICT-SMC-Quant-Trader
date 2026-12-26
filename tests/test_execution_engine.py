from datetime import timedelta
from test_risk_boundary import S,P,L,T
from ict_smc_quant.execution_engine import ExecutionEngine,Intent
from ict_smc_quant.order_simulation import Quote
def test_lifecycle():
    e=ExecutionEngine(S,L,"X","SIM")
    i=Intent("a",P,"X","SIM","v1","e1","limit",102,T,T+timedelta(seconds=5))
    assert e.submit(i,T)==()
    e.on_quote(Quote(T+timedelta(seconds=1),99.9,100),instrument="X",venue="SIM")
    e.on_quote(Quote(T+timedelta(seconds=2),98,98.1),instrument="X",venue="SIM")
    assert [x.state for x in e.events]==["pending","hypothetical_fill","stop_exit"]
    assert e.events[-1].price==98
