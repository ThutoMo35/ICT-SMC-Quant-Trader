from dataclasses import replace
from datetime import timedelta
import pytest
from test_causal_precision_skill import setup, AT
from ict_smc_quant.risk_boundary import Proposal, Snapshot, Limits
from ict_smc_quant.reservations import ReservationBook
from ict_smc_quant.execution_engine import ExecutionEngine
from ict_smc_quant.order_simulation import Quote
from ict_smc_quant.scalp_swing_hybrid import plan_hybrid, simulation_intent

P=Proposal("fixture","buy",100,97,1,1,1,.2,100)
S=Snapshot("fixture",AT,10000,10000,10000,0,0,10000,True,False)
L=Limits(.005,.015,.05,5,60)


def qualified(p=P):
    m15,m1,frames=setup()
    return plan_hybrid(m15,m1,p,as_of=AT,higher_timeframes=frames)


def test_aligned_same_entry_risk_two_distinct_intents():
    plan=qualified()
    assert plan is not None and plan.execution_authorized is False
    a=simulation_intent(plan,"scalp","a")
    b=simulation_intent(plan,"hybrid","b")
    assert a.proposal==b.proposal==P
    assert a.target==103 and b.target==109
    assert b.breakeven_after==3 and b.trailing_activation==6 and b.trailing_distance==3
    assert a.trailing_distance is None
    assert a.expires_at==b.expires_at==AT+timedelta(minutes=1)
    assert plan.scalp_max_hold_seconds==1800 and plan.hybrid_max_hold_seconds==172800
    assert not plan.time_exit_verified
    with pytest.raises(ValueError):simulation_intent(plan,"unknown","x")


@pytest.mark.parametrize("change",[{"side":"sell"},{"stop":99},{"entry":103},{"quantity":0},
                                    {"cost_and_gap_reserve":2},{"entry":float("nan")}])
def test_invalid_reference_or_risk_abstains(change):
    assert qualified(replace(P,**change)) is None


def test_delayed_context_abstains_and_does_not_submit():
    m15,m1,frames=setup()
    frames["H4"][-8]=replace(frames["H4"][-8],received_at=AT-timedelta(seconds=30))
    assert plan_hybrid(m15,m1,P,as_of=AT,higher_timeframes=frames) is None


def test_same_fixture_quote_path_scalp_exits_hybrid_ratchets():
    plan=qualified()
    a=ExecutionEngine(ReservationBook(S,L),"EURUSD","SIM",max_spread=.2,round_trip_cost=.1)
    b=ExecutionEngine(ReservationBook(S,L),"EURUSD","SIM",max_spread=.2,round_trip_cost=.1)
    assert a.submit(simulation_intent(plan,"scalp","a"),AT)==()
    assert b.submit(simulation_intent(plan,"hybrid","b"),AT)==()
    for i,bid,ask in [(1,99.9,100),(2,103,103.1),(3,106.2,106.3),(4,103.1,103.2)]:
        q=Quote(AT+timedelta(seconds=i),bid,ask)
        for eng in (a,b):eng.on_quote(q,instrument="EURUSD",venue="SIM")
    assert a.events[-1].state=="target_exit" and a.events[-1].price==103
    assert b.events[-1].state=="stop_exit" and b.events[-1].price==pytest.approx(103.1)
    assert sum(x.state=="hypothetical_fill" for x in b.events)==1


def test_governor_still_refuses_oversize_and_kill_switch():
    p=replace(P,quantity=100)
    trial=qualified(p)
    assert trial is not None
    e=ExecutionEngine(ReservationBook(S,L),"EURUSD","SIM")
    assert "trade_risk" in e.submit(simulation_intent(trial,"hybrid","a"),AT)
    killed=ExecutionEngine(ReservationBook(replace(S,kill_switch=True),L),"EURUSD","SIM")
    assert "unhealthy_or_killed" in killed.submit(simulation_intent(qualified(),"hybrid","b"),AT)


def test_bearish_hybrid_targets_and_protection_mirror():
    m15,m1,frames=setup()
    def flip(rows):
        return [replace(b,open=300-b.open,high=300-b.low,low=300-b.high,close=300-b.close) for b in rows]
    trial=plan_hybrid(flip(m15),flip(m1),replace(P,side="sell",entry=200,stop=203),
                      as_of=AT,higher_timeframes={k:flip(v) for k,v in frames.items()})
    assert trial is not None
    a,b=simulation_intent(trial,"scalp","a"),simulation_intent(trial,"hybrid","b")
    assert a.target==197 and b.target==191
    assert b.breakeven_after==3 and b.trailing_activation==6 and b.trailing_distance==3
