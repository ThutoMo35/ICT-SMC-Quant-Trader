"""Preregistered deterministic synthetic quote-side replay contract."""
from dataclasses import replace
from datetime import timedelta
import json
import pytest
from ict_smc_quant.poi_sequence import poi_entry_sequence
from ict_smc_quant.spread_forecast import TimedSpreadQuote
from ict_smc_quant.tick_data import TickQuote
from test_poi_sequence import fixture

def setup(bear=False):
    h,l,t=fixture(bear=bear)
    def quote(i,bid,ask,*,sequence=None):
        if bear:bid,ask=220-ask,220-bid
        event=t+timedelta(seconds=i)
        return TimedSpreadQuote(TickQuote("XAUUSD","fixture",event,bid,ask,0,0,
            i if sequence is None else sequence,"a"*64),"SIM",event,"archive_event_time_assumption")
    anchor=quote(0,103.5,103.7)
    seq=poi_entry_sequence(h,l,as_of=t,higher_tf="H4",lower_tf="M15",quote=anchor,
                           max_spread=.3,extra_cost_bps=6)
    assert seq["protection_review"]["status"]=="shadow_protection"
    return seq,anchor,quote

def run(seq,anchor,quotes,**kwargs):
    from ict_smc_quant.quote_exit_replay import replay_poi_limit
    r=replay_poi_limit(seq,anchor,quotes,**kwargs)
    assert not r["actual_fill_observed"] and not r["execution_authorized"]
    json.dumps(r,allow_nan=False)
    return r

@pytest.mark.parametrize("bear",[False,True])
def test_strict_penetration_then_target_with_cost_once(bear):
    seq,a,q=setup(bear)
    p=seq["protection_review"];target=p["target"]
    # With mirror prices, initial bid/ask must actually penetrate entry side.
    # Equality at either entry or target is not a fill.
    future=[q(1,100.8,101),q(2,100.7,100.9),q(3,108.5,108.6),
            q(4,108.7,108.8)]
    r=run(seq,a,future)
    assert r["status"]=="target",r
    assert r["entry_event_at"]==future[1].quote.timestamp.isoformat()
    assert r["exit_event_at"]==future[3].quote.timestamp.isoformat()
    assert r["entry"]==p["entry_midpoint"]
    assert r["exit"]==target
    assert r["net_r"]==pytest.approx(p["net_reward_r"])
    assert r["bounded_quote_coverage"]

@pytest.mark.parametrize("bear",[False,True])
def test_gap_stop_is_adverse_observed_side(bear):
    seq,a,q=setup(bear)
    r=run(seq,a,[q(1,100.7,100.9),q(2,96.5,96.7)])
    assert r["status"]=="stop"
    assert r["exit"]==pytest.approx(123.5 if bear else 96.5)
    assert r["net_r"]<-1

def test_pending_sweep_invalidation_and_spread_veto():
    seq,a,q=setup()
    r=run(seq,a,[q(1,97.5,97.7)])
    assert r["status"]=="pre_entry_invalidated" and r["net_r"] is None
    r=run(seq,a,[q(1,100.7,101.2)])
    assert r["status"]=="spread_veto" and r["net_r"] is None

def test_missing_quote_gap_and_same_ms_are_not_scored():
    seq,a,q=setup()
    for path in ([q(6,100.7,100.9,sequence=1)],
                 [q(1,100.7,100.9),q(1,108.8,109.0,sequence=2)],
                 [q(1,100.7,100.9),q(2,108.8,109,sequence=3)]):
        r=run(seq,a,path)
        assert r["status"] in ("uncovered_quote_gap","nonmonotonic_quote_path","source_sequence_gap")
        assert r["net_r"] is None and not r["bounded_quote_coverage"]

def test_insufficient_path_stays_unresolved_without_scoring():
    seq,a,q=setup()
    assert run(seq,a,[])["status"]=="unresolved_pending"
    r=run(seq,a,[q(1,100.7,100.9)])
    assert r["status"]=="unresolved_position" and r["net_r"] is None

def test_expiry_and_horizon_have_deterministic_boundary():
    seq,a,q=setup()
    # 1 M15 bar limit lifetime; exact expiry takes precedence.
    path=[q(i,103.5,103.7,sequence=i//5) for i in range(5,900,5)]
    r=run(seq,a,[*path,q(900,100.7,100.9,sequence=180)])
    assert r["status"]=="expired" and r["net_r"] is None
    # Four M15 bars from decision, not four from a late fill.
    path=[q(5,100.7,100.9,sequence=1)]+[q(i,102,102.1,sequence=i//5) for i in range(10,3601,5)]
    r=run(seq,a,path)
    assert r["status"]=="time_exit" and r["exit"]==102
    assert r["exit_event_at"]==path[-1].quote.timestamp.isoformat()

def test_wrong_source_late_receipt_or_changed_plan_not_scored():
    seq,a,q=setup()
    raw=q(1,100.7,100.9)
    for bad in (replace(raw,venue="OTHER"),
                replace(raw,quote=replace(raw.quote,source_id="other")),
                replace(raw,received_at=raw.received_at+timedelta(seconds=6),receipt_basis="observed_receipt")):
        assert run(seq,a,[bad])["net_r"] is None
    changed=dict(seq,protection_review=dict(seq["protection_review"],target=150))
    assert run(changed,a,[raw])["status"]=="invalid_plan"

def test_spread_and_cost_stress_are_independent():
    seq,a,q=setup()
    path=[q(1,100.7,100.9),q(2,108.7,108.8)]
    base=run(seq,a,path)
    cost=run(seq,a,path,cost_multiplier=2)
    spread=run(seq,a,path,spread_multiplier=2)
    assert base["status"]==cost["status"]=="target"
    assert cost["net_r"]<base["net_r"]
    assert spread["status"]=="stress_anchor_unqualified" and spread["net_r"] is None

def test_file_rollover_requires_zero_new_sequence_no_reappearance():
    seq,a,q=setup()
    n=replace(q(1,100.7,100.9),quote=replace(q(1,100.7,100.9).quote,sequence=0,source_file_sha256="b"*64))
    bad=replace(n,quote=replace(n.quote,sequence=2))
    assert run(seq,a,[bad])["status"]=="source_sequence_gap"
    assert run(seq,a,[n,q(2,108.7,108.8,sequence=0)])["status"]=="source_sequence_gap"
    nextq=replace(q(2,108.7,108.8),quote=replace(q(2,108.7,108.8).quote,sequence=1,source_file_sha256="b"*64))
    assert run(seq,a,[n,nextq])["status"]=="target"

def test_valid_spread_stress_can_remove_a_marginal_limit_touch():
    h,l,t=fixture()
    seq,a,q=setup()
    a=replace(a,quote=replace(a.quote,bid=103.6,ask=103.7))
    seq=poi_entry_sequence(h,l,as_of=t,higher_tf="H4",lower_tf="M15",quote=a,
                           max_spread=.3,extra_cost_bps=6)
    path=[q(1,100.85,100.99),q(2,108.7,108.8)]
    base=run(seq,a,path);stress=run(seq,a,path,spread_multiplier=2)
    assert base["status"]=="target"
    assert stress["status"]=="unresolved_pending" and stress["net_r"] is None

def test_target_equality_not_scored_and_future_path_not_used_after_exit():
    seq,a,q=setup()
    target=seq["protection_review"]["target"]
    at_target=q(2,target,target+.1)
    r=run(seq,a,[q(1,100.7,100.9),at_target])
    assert r["status"]=="unresolved_position"
    r=run(seq,a,[q(1,100.7,100.9),q(2,108.7,108.8),q(20,50,51)])
    assert r["status"]=="target" and r["observations"]==2

def test_late_receipt_cannot_retroactively_fill_at_expiry():
    seq,a,q=setup()
    # Observed-receipt mode with a one-second late quote near expiration.
    def observed(x):return replace(x,receipt_basis="observed_receipt")
    a=observed(a)
    h,l,t=fixture()
    seq=poi_entry_sequence(h,l,as_of=t,higher_tf="H4",lower_tf="M15",
                           quote=a,max_spread=.3,extra_cost_bps=6)
    path=[observed(q(i,103.5,103.7,sequence=i//5)) for i in range(5,900,5)]
    x=observed(q(899,100.7,100.9,sequence=180))
    # Four-second event gap, five-second availability gap: receipt
    # reaches the exact expiry, hence the limit is expired.
    x=replace(x,received_at=x.received_at+timedelta(seconds=1))
    assert run(seq,a,[*path,x])["status"]=="expired"
