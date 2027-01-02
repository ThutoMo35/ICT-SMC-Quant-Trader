"""Synthetic execution stress replay, not a strategy profitability test."""
import json
from datetime import datetime, timezone, timedelta
from dataclasses import replace
from ict_smc_quant.risk_boundary import Snapshot, Proposal, Limits
from ict_smc_quant.reservations import ReservationBook
from ict_smc_quant.execution_engine import ExecutionEngine, Intent
from ict_smc_quant.order_simulation import Quote
from ict_smc_quant.risk_metrics import simulated_trade_validation_metrics

def run():
    t=datetime(2026,1,1,tzinfo=timezone.utc)
    s=Snapshot("synthetic",t,10000,10000,10000,0,0,10000,True,False)
    clock=[t]
    book=ReservationBook(s,Limits(.005,.015,.05,5,5),
        account_source=lambda:replace(book.snapshot,observed_at=clock[0]))
    engine=ExecutionEngine(book,"X","SIM",max_spread=.2,round_trip_cost=1)
    curve=[10000]; results=[]
    for i,move in enumerate([2.5,-1.2,2.5,-1.2,2.5,2.5,-1.2,-1.2,2.5,-1.2]):
        now=t+timedelta(seconds=10*i)
        if i:
            clock[0]=now
            book.reconcile(now)
        p=Proposal("synthetic","buy",100,99,10,1,1,1,100)
        intent=Intent(str(i),p,"X","SIM","synthetic-v1","fixture-"+str(i),"limit",102,now,now+timedelta(seconds=4))
        reasons=engine.submit(intent,now)
        if reasons:
            results.append(dict(id=i,rejected=list(reasons)))
            continue
        engine.on_quote(Quote(now+timedelta(seconds=1),99.9,100),instrument="X",venue="SIM")
        engine.on_quote(Quote(now+timedelta(seconds=2),100+move,100+move+.1),instrument="X",venue="SIM")
        e=engine.events[-1]
        results.append(dict(id=i,state=e.state,pnl=e.net_pnl))
        curve.append(book.snapshot.equity)
    pnl=[x["pnl"] for x in results if x.get("pnl") is not None]
    assert abs(curve[-1]-10000-sum(pnl))<1e-8
    assert book.snapshot.reserved_loss<1e-8
    assert len(pnl)==10
    return dict(synthetic=True,trade_validation=simulated_trade_validation_metrics(engine.events),trades=results,equity=curve,win_rate=sum(x>0 for x in pnl)/len(pnl),net=sum(pnl),max_drawdown=max(1-v/max(curve[:i+1]) for i,v in enumerate(curve)))
if __name__=="__main__": print(json.dumps(run(),indent=2))
