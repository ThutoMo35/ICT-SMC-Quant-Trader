"""Frozen structural and quote-side protection contracts; not performance."""
from dataclasses import replace
from datetime import timedelta
import math
import pytest
from ict_smc_quant.poi_sequence import poi_entry_sequence
from ict_smc_quant.tick_data import TickQuote
from ict_smc_quant.spread_forecast import TimedSpreadQuote
from test_poi_sequence import fixture

def proposal(h,l,t,quote=None,**kwargs):
    return poi_entry_sequence(h,l,as_of=t,higher_tf="H4",lower_tf="M15",
                              quote=quote,**kwargs)["protection_review"]

def evidence(t,bid=103.5,ask=103.7):
    q=TickQuote("XAUUSD","fixture",t,bid,ask,0,0,1,"a"*64)
    return TimedSpreadQuote(q,"SIM",t,"observed_receipt")

@pytest.mark.parametrize("bear",[False,True])
def test_quote_scoped_gross_and_net_risk(bear):
    h,l,t=fixture(bear=bear)
    q=evidence(t,116.3,116.5) if bear else evidence(t)
    result=proposal(h,l,t,q,max_spread=.3,extra_cost_bps=6)
    assert result["status"]=="shadow_protection",result
    entry=119 if bear else 101
    s=-1 if bear else 1
    assert result["entry_midpoint"]==pytest.approx(entry)
    assert s*(entry-result["stop"])>0
    assert s*(result["sweep_extreme"]-result["stop"])>0
    assert s*(result["target"]-entry)==pytest.approx(2*result["risk_distance"])
    cost=entry*.0006
    assert result["net_reward_r"]==pytest.approx((2*result["risk_distance"]-cost)/(result["risk_distance"]+cost))
    assert s*(result["net_2r_target"]-entry)==pytest.approx(2*result["risk_distance"]+3*cost)
    assert result["entry_filled"] is False and result["execution_authorized"] is False
    assert result["quote_file_sha256"]=="a"*64

def test_missing_quote_cost_or_cap_is_explicit_abstention():
    h,l,t=fixture()
    q=evidence(t)
    assert proposal(h,l,t)["reason"]=="missing_quote"
    assert proposal(h,l,t,q,max_spread=.3)["reason"]=="missing_or_invalid_cost_policy"
    assert proposal(h,l,t,q,extra_cost_bps=6)["reason"]=="missing_or_invalid_cost_policy"
    for invalid in (-1,math.inf,math.nan,True,None):
        assert proposal(h,l,t,q,max_spread=.3,extra_cost_bps=invalid)["status"]=="abstain"

def test_quote_scope_causality_and_max_spread():
    h,l,t=fixture()
    q=evidence(t)
    for altered in (replace(q,venue="OTHER"),
                    replace(q,quote=replace(q.quote,instrument="EURUSD")),
                    evidence(t-timedelta(seconds=1)), evidence(t+timedelta(seconds=1)),
                    replace(q,received_at=t+timedelta(seconds=1))):
        assert proposal(h,l,t,altered,max_spread=.3,extra_cost_bps=6)["status"]=="abstain"
    assert proposal(h,l,t+timedelta(seconds=6),q,max_spread=.3,extra_cost_bps=6)["reason"]=="stale_quote"
    assert proposal(h,l,t,evidence(t,103.5,104),max_spread=.3,extra_cost_bps=6)["reason"]=="spread_limit"

@pytest.mark.parametrize("bid,ask",[(101,101.2),(100.9,101.1),(100,100.2),(97.5,97.7)])
def test_already_crossed_midpoint_does_not_infer_fill(bid,ask):
    h,l,t=fixture()
    r=proposal(h,l,t,evidence(t,bid,ask),max_spread=.3,extra_cost_bps=6)
    assert r["reason"]=="midpoint_reached_or_wrong_side"
    assert r["entry_filled"] is False

def test_bearish_midpoint_touch_mirrors_bullish():
    h,l,t=fixture(bear=True)
    assert proposal(h,l,t,evidence(t,118.9,119.1),max_spread=.3,extra_cost_bps=6)["reason"]=="midpoint_reached_or_wrong_side"

def test_archive_receipt_basis_not_live_evidence():
    h,l,t=fixture()
    q=replace(evidence(t),receipt_basis="archive_event_time_assumption")
    r=proposal(h,l,t,q,max_spread=.3,extra_cost_bps=6)
    assert r["status"]=="shadow_protection"
    assert r["quote_receipt_basis"]=="archive_event_time_assumption"
    assert r["execution_authorized"] is False

def test_existing_top_down_projection_and_default_no_quote():
    from ict_smc_quant.structure_context import safe_top_down_context
    h,l,t=fixture()
    baseline=safe_top_down_context(l,as_of=t,higher_timeframes={"H4":h})
    qualified=safe_top_down_context(l,as_of=t,higher_timeframes={"H4":h},
                                    poi_quote=evidence(t),poi_max_spread=.3,poi_extra_cost_bps=6)
    assert baseline["poi_entry_sequences"]["H4/M15"]["protection_review"]["reason"]=="missing_quote"
    assert qualified["poi_entry_sequences"]["H4/M15"]["protection_review"]["status"]=="shadow_protection"
    assert qualified["poi_entry_sequences"]["H1/M5"]["protection_review"]["reason"]=="sequence_not_qualified"
    assert (qualified["status"],qualified["direction"],qualified["execution_authorized"])==(
        baseline["status"],baseline["direction"],baseline["execution_authorized"])

def test_unfavourable_or_impossible_geometry_does_not_qualify():
    h,l,t=fixture()
    for cost in (10000,1e308):
        assert proposal(h,l,t,evidence(t),max_spread=.3,extra_cost_bps=cost)["status"]=="abstain"
    # A cap can exceed the distance to a meaningful positive protective stop.
    assert proposal(h,l,t,evidence(t),max_spread=200,extra_cost_bps=6)["status"]=="abstain"
