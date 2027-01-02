"""Synthetic chronology contracts. These are not profitability tests."""
from dataclasses import replace
from datetime import datetime,timedelta,timezone
from math import sin,pi
import pytest
from ict_smc_quant.contracts import MarketBar
from ict_smc_quant.data_pipeline import timeframe_seconds
from ict_smc_quant.entry_context import entry_context
from ict_smc_quant.structure_context import structure,safe_top_down_context
from ict_smc_quant import structure_context

def fixture(htf="H4",ltf="M15",bear=False):
    hs=timedelta(seconds=timeframe_seconds(htf));ls=timedelta(seconds=timeframe_seconds(ltf))
    end=datetime(2026,1,5,tzinfo=timezone.utc);start=end-37*ls
    def bar(tf,t,step,o,h,l,c):
        if bear:o,h,l,c=220-o,220-l,220-h,220-c
        return MarketBar("XAUUSD","SIM",tf,t,t+step,o,h,l,c)
    high=[bar(htf,end-(16-i)*hs,hs,96.5,97,96,96.7) for i in range(16)]
    high[14]=bar(htf,high[14].timestamp,hs,96.5,101.5,96.2,101)
    high[15]=bar(htf,high[15].timestamp,hs,100,101,99,100)
    low=[]
    for i in range(47):
        v=110-.25*i+2*sin(i*pi/4)
        low.append(bar(ltf,start+i*ls,ls,v,v+.5,v-.5,v+.1))
    low[43]=bar(ltf,low[43].timestamp,ls,100.3,101.2,97.6,100.2)
    low[44]=bar(ltf,low[44].timestamp,ls,99,99.5,98.5,99.1)
    low[45]=bar(ltf,low[45].timestamp,ls,99,104,98.8,103.5)
    low[46]=bar(ltf,low[46].timestamp,ls,103,104,102.5,103.7)
    return high,low,low[-1].received_at

def evaluate(h,l,t,htf="H4",ltf="M15"):
    from ict_smc_quant.poi_sequence import poi_entry_sequence
    return poi_entry_sequence(h,l,as_of=t,higher_tf=htf,lower_tf=ltf)

@pytest.mark.parametrize("htf,ltf",[("D1","H1"),("H4","M15"),("H1","M5")])
@pytest.mark.parametrize("bear",[False,True])
def test_chronology_links_actual_canonical_detectors(htf,ltf,bear):
    h,l,t=fixture(htf,ltf,bear)
    r=evaluate(h,l,t,htf,ltf)
    assert r["status"]=="shadow_sequence",r
    assert r["direction"]==("bearish" if bear else "bullish")
    assert r["poi"]["source"]==entry_context(h,minutes=timeframe_seconds(htf)//60,as_of=t)[0]["source"]
    assert r["sweep"]["pivot_at"]==l[38].timestamp.isoformat()
    assert r["sweep"]["event_open"]==l[43].timestamp.isoformat()
    assert r["mss"]["event_open"]==l[45].timestamp.isoformat()
    assert r["fvg"]["confirmed_at"]==l[46].timestamp.isoformat()
    assert r["entry_midpoint"]==pytest.approx(119 if bear else 101)
    assert r["sweep_extreme"]==pytest.approx(122.4 if bear else 97.6)
    assert r["execution_authorized"] is False
    assert r["entry_filled"] is False
    assert len(r["sequence_id"])==64

def test_unavailable_order_and_receipt_chronology_fail_closed():
    h,l,t=fixture()
    # Ready only after pivot began: a later-known HTF POI cannot be used at the tap.
    h_late=[*h[:-1],replace(h[-1],received_at=l[38].timestamp+timedelta(seconds=1))]
    assert evaluate(h_late,l,t)["status"]=="abstain"
    for late,cutoff in [(43,l[45].received_at),(45,l[46].received_at),(40,l[43].timestamp),(42,l[43].received_at)]:
        altered=list(l);altered[late]=replace(altered[late],received_at=cutoff+timedelta(seconds=1))
        assert evaluate(h,altered,t)["status"]=="abstain"

def test_future_receipts_cannot_change_sequence_but_midpoint_fill_invalidates():
    h,l,t=fixture();base=evaluate(h,l,t)
    future=replace(l[-1],timestamp=t,received_at=t+timedelta(minutes=15),low=100.8)
    assert evaluate(h,[*l,future],t)==base
    assert evaluate(h,[*l,future],future.received_at)["status"]=="abstain"
    assert evaluate(h,l,t+timedelta(minutes=15))["status"]=="abstain"

def test_wrong_scope_timeframe_and_ambiguous_sweep_abstain():
    h,l,t=fixture()
    assert evaluate(h,[replace(x,venue="OTHER") for x in l],t)["status"]=="abstain"
    assert evaluate(h,l,t,"H1","M15")["status"]=="abstain"
    ambiguous=list(l);ambiguous[43]=replace(l[43],high=105)
    assert evaluate(h,ambiguous,t)["status"]=="abstain"
    missing=l[:42]+l[43:]
    assert evaluate(h,missing,t)["status"]=="abstain"

def test_canonical_structure_has_event_lineage_without_replacing_baseline():
    _,l,t=fixture()
    s=structure(l[:44],as_of=l[43].received_at,timeframe="M15")
    e=next(x for x in s["market_structure_labels"] if x["code"]=="SSL_SWING_RECLAIM")
    assert e["pivot_at"]==l[38].timestamp.isoformat()
    assert e["reference_available_at"]<=l[43].timestamp.isoformat()
    m=structure(l[:46],as_of=l[45].received_at,timeframe="M15")
    e=next(x for x in m["market_structure_labels"] if x["code"]=="MSS")
    assert e["event_open"]==l[45].timestamp.isoformat() and e["pivot_at"]==l[42].timestamp.isoformat()

def test_top_down_diagnostic_projects_sequence_without_trade_authority():
    h,l,t=fixture()
    r=safe_top_down_context(l,as_of=t,higher_timeframes={"H4":h})
    assert r["poi_entry_sequences"]["H4/M15"]["status"]=="shadow_sequence"
    assert r["poi_entry_sequences"]["H1/M5"]["status"]=="abstain"
    assert r["status"]=="abstain" and not r["execution_authorized"]

def test_ordinary_receipt_latency_does_not_imply_an_earlier_fill():
    h,l,t=fixture()
    reference=evaluate(h,l,t)
    delay=timedelta(seconds=2)
    r=evaluate([replace(x,received_at=x.received_at+delay) for x in h],
               [replace(x,received_at=x.received_at+delay) for x in l],t+delay)
    assert r["status"]=="shadow_sequence"
    assert r["sequence_id"]==reference["sequence_id"]
    assert r["available_at"]==(t+delay).isoformat() and not r["entry_filled"]

def test_lower_bar_breach_of_higher_poi_invalidates_before_htf_close():
    h,l,t=fixture()
    assert evaluate(h,l,t)["status"]=="shadow_sequence"
    # The enclosing H4 candle has not closed, but the wick through the
    # original POI is already observable on M15.
    for price in (96.9,97.0):
        altered=list(l);altered[43]=replace(l[43],low=price)
        assert evaluate(h,altered,t)["status"]=="abstain"

def test_same_bar_sweep_and_shift_cannot_be_linked_as_distinct_events():
    h,l,t=fixture()
    # Remove the earlier sweep. Its substitute is the displacement bar,
    # which cannot simultaneously be the prerequisite sweep.
    altered=list(l);altered[43]=replace(l[43],low=98.4)
    altered[45]=replace(l[45],low=97.6)
    assert evaluate(h,altered,t)["status"]=="abstain"
