"""Synthetic execution stress, not signal discovery or profitability evidence."""
import json, random
from collections import Counter
from datetime import datetime, timezone, timedelta
from dataclasses import replace
from ict_smc_quant.risk_boundary import Snapshot, Proposal, Limits
from ict_smc_quant.reservations import ReservationBook
from ict_smc_quant.execution_engine import ExecutionEngine, Intent
from ict_smc_quant.order_simulation import Quote

def run(seed=42):
    rng=random.Random(seed)
    reports=[]
    for regime,prob in [("balanced",.45),("adverse",.2),("favorable",.65),("gap_stress",.45)]:
        t=datetime(2026,1,1,tzinfo=timezone.utc)
        clock=[t]
        book=ReservationBook(Snapshot("sim",t,10000,10000,10000,0,0,10000,True,False),
            Limits(.005,.015,.05,5,5),account_source=lambda:replace(book.snapshot,observed_at=clock[0]))
        e=ExecutionEngine(book,"X","SIM",max_spread=.2,round_trip_cost=5)
        pnl=[]; rejects=Counter(); exits=Counter(); curve=[10000]; timeline=[10000]
        for i in range(250):
            now=t+timedelta(seconds=10*i)
            if i:
                clock[0]=now; book.reconcile(now)
            buy=i%2==0; d=1 if buy else -1
            qty=max(1,int(book.snapshot.equity*.005-5))
            p=Proposal("sim","buy" if buy else "sell",100,100-d,qty,1,1,5,qty*10)
            intent=Intent(str(i),p,"X","SIM","stress-v1",str(i),"limit",100+3*d,now,now+timedelta(seconds=4))
            reasons=e.submit(intent,now)
            if reasons:
                rejects.update(reasons); timeline.append(book.snapshot.equity); continue
            bid=99.9 if buy else 100
            e.on_quote(Quote(now+timedelta(seconds=1),bid,bid+.1),instrument="X",venue="SIM")
            win=rng.random()<prob
            move=3.2 if win else (-4 if regime=="gap_stress" and rng.random()<.3 else -1.1)
            mark=100+d*move
            bid=mark if buy else mark-.1
            e.on_quote(Quote(now+timedelta(seconds=2),bid,bid+.1),instrument="X",venue="SIM")
            event=e.events[-1]; exits[event.state]+=1
            assert event.net_pnl is not None, event
            pnl.append(event.net_pnl); curve.append(book.snapshot.equity); timeline.append(book.snapshot.equity)
            assert abs(book.snapshot.reserved_loss)<1e-7
        assert abs(curve[-1]-10000-sum(pnl))<1e-7
        reports.append(dict(regime=regime,attempts=250,closed=len(pnl),rejections=dict(rejects),exits=dict(exits),net=curve[-1]-10000,win_rate=sum(x>0 for x in pnl)/max(1,len(pnl)),drawdown=max(1-v/max(curve[:i+1]) for i,v in enumerate(curve)),equity=curve[-1],equity_curve=timeline,closed_equity_curve=curve,daily_start_equity=book.snapshot.daily_start_equity,peak_equity=book.snapshot.peak_equity))
    print(json.dumps(reports,indent=2))
if __name__=="__main__": run()
