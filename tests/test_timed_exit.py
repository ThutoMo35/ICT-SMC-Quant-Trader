"""Elapsed holding exits are actual simulator quote events, not clock fills."""
from dataclasses import replace
from datetime import timedelta
import json

import pytest
from ict_smc_quant.execution_engine import ExecutionEngine,Intent
from ict_smc_quant.reservations import ReservationBook
from ict_smc_quant.order_simulation import Quote
from ict_smc_quant.paper_attribution import verify_outcome,seal
from test_risk_boundary import S,P,L,T
from test_unified_runtime import T as RT, SEC, cycle, runtime
from test_paper_ledger import with_store
from ict_smc_quant.telemetry import TelemetryStore


def engine(side="buy",cap=2):
    p=P if side=="buy" else replace(P,side="sell",stop=101)
    book=ReservationBook(S,L)
    e=ExecutionEngine(book,"X","SIM",max_spread=.2,round_trip_cost=.1)
    i=Intent("timed",p,"X","SIM","fixture-v1","receipt","limit",102 if side=="buy" else 98,
             T,T+timedelta(seconds=5),max_holding_seconds=cap)
    return e,book,i


def quote(e,n,bid,ask):
    e.on_quote(Quote(T+timedelta(seconds=n),bid,ask),instrument="X",venue="SIM")


@pytest.mark.parametrize("side",["buy","sell"])
def test_deadline_begins_at_fill_and_uses_exit_side(side):
    e,book,i=engine(side,2)
    assert e.submit(i,T)==()
    quote(e,2,99.9,100) if side=="buy" else quote(e,2,100,100.1)
    assert e.events[-1].state=="hypothetical_fill"
    # Submission+2 is fill, not the holding deadline.
    quote(e,3,99.6,99.7) if side=="buy" else quote(e,3,100.3,100.4)
    assert e.events[-1].state=="hypothetical_fill"
    quote(e,4,99.6,99.7) if side=="buy" else quote(e,4,100.3,100.4)
    assert e.events[-1].state=="time_exit"
    assert e.events[-1].price==pytest.approx(99.6 if side=="buy" else 100.4)
    assert e.events[-1].net_pnl==pytest.approx(-4.1)
    assert book.snapshot.reserved_loss==0
    quote(e,5,99.6,99.7)
    assert len([x for x in e.events if x.net_pnl is not None])==1


def test_no_quote_no_exit_late_wide_quote_and_kill_does_not_prevent_exit():
    e,book,i=engine()
    assert e.submit(i,T)==()
    quote(e,1,99.9,100)
    e.review_pending(T+timedelta(seconds=4))
    assert e.events[-1].state=="hypothetical_fill" and book.snapshot.reserved_loss>0
    book.halt()
    quote(e,10,99.5,100.5)
    assert e.events[-1].state=="time_exit" and e.events[-1].at==T+timedelta(seconds=10)
    assert e.events[-1].price==99.5 and book.snapshot.reserved_loss==0


@pytest.mark.parametrize("bid,ask,reason,price",[(98,98.1,"stop_exit",98),(103,103.1,"target_exit",102)])
def test_existing_protection_takes_priority_at_elapsed_deadline(bid,ask,reason,price):
    e,book,i=engine()
    assert e.submit(i,T)==()
    quote(e,1,99.9,100)
    quote(e,3,bid,ask)
    assert e.events[-1].state==reason and e.events[-1].price==price


@pytest.mark.parametrize("cap",[True,0,-1,1.5,float("inf"),10**12,"2"])
def test_invalid_cap_never_reserves(cap):
    e,book,i=engine(cap=cap)
    assert e.submit(i,T)==("invalid_holding_period",)
    assert book.snapshot.reserved_loss==0 and not e.events


def test_uncapped_baseline_remains_open_and_pending_time_is_separate():
    e,book,i=engine(cap=None)
    assert e.submit(i,T)==()
    quote(e,1,99.9,100)
    quote(e,10,99.5,99.6)
    assert e.events[-1].state=="hypothetical_fill"
    e,book,i=engine()
    assert e.submit(i,T)==()
    quote(e,5,99.9,100)
    assert e.events[-1].state=="expired"


def test_timed_runtime_receipt_persists_and_rejects_early_or_uncapped_claim(tmp_path):
    store=TelemetryStore(tmp_path/"time-ledger")
    rt=with_store(store)
    d=cycle(rt,max_holding_seconds=2)["paper_decision_receipt"]
    assert d["policy"]["protection"]["max_holding_seconds"]==2
    rt.on_quote(Quote(RT+SEC,98.9,99))
    # Delayed next observed executable quote, no invented fill at deadline.
    r=rt.on_quote(Quote(RT+5*SEC,99.3,99.4))
    o=r["paper_outcome_receipts"][0]
    assert o["exit_reason"]=="time_exit" and o["simulated_exit_price"]==99.3
    assert o["holding_deadline"]==(RT+3*SEC).isoformat()
    assert o["holding_duration_seconds"]==4 and o["exit_after_deadline_seconds"]==2
    assert o["forecast_realized_comparison_eligible"] is False
    score=store.paper_performance()["groups"][0]
    assert score["closed_count"]==1
    assert score["exit_reason_counts"]=={"stop_exit":0,"target_exit":0,"time_exit":1}
    assert score["capped_closed_count"]==score["delayed_capped_exit_count"]==1
    assert score["max_observed_holding_seconds"]==4 and score["max_exit_after_deadline_seconds"]==2
    reloaded=TelemetryStore(tmp_path/"time-ledger")
    assert reloaded.record_paper_outcome(o) is False
    early=json.loads(seal({**{k:v for k,v in o.items() if k!="receipt_id"},
                         "simulated_exit_at":(RT+2*SEC).isoformat()}))
    with pytest.raises(ValueError):verify_outcome(early,d)
    forged=json.loads(seal({**{k:v for k,v in o.items() if k!="receipt_id"},
                         "exit_after_deadline_seconds":0}))
    with pytest.raises(ValueError):verify_outcome(forged,d)
    old=runtime()
    old_d=cycle(old)["paper_decision_receipt"]
    old.on_quote(Quote(RT+SEC,98.9,99))
    old_o=old.on_quote(Quote(RT+2*SEC,104,104.1))["paper_outcome_receipts"][0]
    assert "holding_deadline" not in old_o
    forged_old=json.loads(seal({**{k:v for k,v in old_o.items() if k!="receipt_id"},"exit_reason":"time_exit"}))
    with pytest.raises(ValueError):verify_outcome(forged_old,old_d)
    assert old_d["configuration_id"]!=d["configuration_id"]


def test_hybrid_profile_caps_reach_intents():
    from test_scalp_swing_hybrid import qualified
    from ict_smc_quant.scalp_swing_hybrid import simulation_intent
    trial=qualified()
    assert trial.time_exit_verified
    assert simulation_intent(trial,"scalp","s").max_holding_seconds==1800
    assert simulation_intent(trial,"hybrid","h").max_holding_seconds==172800


def test_hold_deadline_persists_through_stop_ratchet():
    e,book,i=engine(cap=5)
    i=replace(i,target=104,trailing_distance=1,trailing_activation=1,trailing_step=.1)
    assert e.submit(i,T)==()
    quote(e,1,99.9,100)
    quote(e,3,102,102.1)
    assert e.events[-1].state=="stop_updated"
    quote(e,6,101.5,101.6)
    assert e.events[-1].state=="time_exit" and e.events[-1].price==101.5


def test_actual_profile_48h_time_cap_cross_day_does_not_reset_risk():
    from test_scalp_swing_hybrid import qualified, S as snapshot,L as limits,AT
    trial=qualified()
    from ict_smc_quant.scalp_swing_hybrid import simulation_intent
    for arm,seconds in (("scalp",1800),("hybrid",172800)):
        book=ReservationBook(snapshot,limits)
        e=ExecutionEngine(book,"EURUSD","SIM",max_spread=.2,round_trip_cost=.1)
        assert e.submit(simulation_intent(trial,arm,"arm"),AT)==()
        fill=AT+timedelta(seconds=1)
        e.on_quote(Quote(fill,99.9,100),instrument="EURUSD",venue="SIM")
        before=fill+timedelta(seconds=seconds-1)
        e.on_quote(Quote(before,100.1,100.2),instrument="EURUSD",venue="SIM")
        assert e.events[-1].state=="hypothetical_fill"
        deadline=fill+timedelta(seconds=seconds)
        e.on_quote(Quote(deadline,100.2,100.3),instrument="EURUSD",venue="SIM")
        assert e.events[-1].state=="time_exit" and e.events[-1].at==deadline
        assert book.snapshot.reserved_loss==0
        if arm=="hybrid":
            assert "day_baseline_unverified" in book.reserve("new",trial.proposal,deadline)


def test_bad_runtime_cap_fails_before_decision_and_reservation():
    rt=runtime()
    with pytest.raises(ValueError,match="holding period"):
        cycle(rt,max_holding_seconds=True)
    assert rt.book.snapshot.reserved_loss==0 and not rt.engine.events
