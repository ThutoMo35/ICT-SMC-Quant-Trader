from datetime import datetime,timedelta,timezone
from decimal import Decimal
from dataclasses import replace
import pytest
from ict_smc_quant.footprint import TradePrint,footprint,binance_aggregate_prints
T=datetime(2026,1,1,tzinfo=timezone.utc)
def test_true_side_aggregation_and_partial_distinction():
    t=T+timedelta(seconds=1);receipt=T+timedelta(seconds=2)
    rows=[{"a":1,"T":int(t.timestamp()*1000),"p":"10","q":"2","m":False},
          {"a":2,"T":int(t.timestamp()*1000),"p":"10","q":"1","m":True}]
    prints=binance_aggregate_prints(rows,instrument="BTCUSDT",received_at=receipt)
    kw=dict(start=T,end=receipt,as_of=receipt,bin_size=Decimal("1"))
    r=footprint(prints,**kw,window_complete=True)
    assert r["delta"]=="1" and r["total_volume"]=="3" and r["status"]=="observed_window"
    assert not r["execution_authorized"]
    assert footprint(prints,**kw)["status"]=="partial_or_unknown_side"
    with pytest.raises(ValueError):footprint(prints+[prints[0]],**kw)
    with pytest.raises(ValueError):footprint([replace(prints[0],received_at=receipt+timedelta(seconds=1))],**kw)
def test_unknown_side_never_qualifies():
    p=TradePrint("X","VENUE","1",T,T,Decimal("1"),Decimal("3"),"unknown")
    r=footprint([p],start=T,end=T+timedelta(seconds=1),as_of=T+timedelta(seconds=1),bin_size=Decimal(".1"),window_complete=True)
    assert r["status"]=="partial_or_unknown_side" and r["delta"]=="0"

def _flow(early,late,**kw):
    prints=[TradePrint("BTCUSDT","VENUE",str(i),T+timedelta(seconds=sec),
                      T+timedelta(seconds=sec),Decimal(str(price)),Decimal(str(qty)),side)
            for i,(sec,price,qty,side) in enumerate(early+late)]
    args=dict(start=T,end=T+timedelta(seconds=10),as_of=T+timedelta(seconds=10),
              bin_size=Decimal("1"),minimum_volume=Decimal("1"),window_complete=True)
    args.update(kw)
    return footprint(prints,**args)

@pytest.mark.parametrize("sign,side",[(1,"buy"),(-1,"sell")])
def test_flow_absorption_reuses_proxy_at_recent_extreme(sign,side):
    early=[(1,100,4,side),(2,100+sign,4,side),(3,100+3*sign,4,side)]
    late=[(6,100+3*sign,8,side),(7,100+3*sign,8,side),(8,100+3*sign,8,side)]
    r=_flow(early,late)["reversal_context"]
    assert r["status"]=="observed_proxy" and r["absorption"]["aggressor_side"]==side
    assert r["exhaustion"] is None and not r["execution_authorized"]
    assert not r["passive_replenishment_verified"]

@pytest.mark.parametrize("sign,side",[(1,"buy"),(-1,"sell")])
def test_flow_exhaustion_fading_delta_and_stalled_price(sign,side):
    early=[(1,100,10,side),(2,100+sign,10,side),(3,100+3*sign,10,side)]
    late=[(6,100+3*sign,1,side),(7,100+3*sign,1,side),(8,100+3*sign,1,side)]
    r=_flow(early,late)["reversal_context"]
    assert r["exhaustion"]["aggressor_side"]==side
    assert r["exhaustion"]["signed_volume_ratio"]==.1
    # Same-side patterns are not independent votes.
    assert r["exhaustion"]["candidate_only"] is True

def test_flow_no_stall_no_candidate_and_missing_data():
    early=[(1,100,10,"buy"),(2,101,10,"buy"),(3,103,10,"buy")]
    late=[(6,103,1,"buy"),(7,105,1,"buy"),(8,106,1,"buy")]
    r=_flow(early,late)["reversal_context"]
    assert r["absorption"] is None and r["exhaustion"] is None
    assert _flow(early,late,window_complete=False)["reversal_context"]["status"]=="unavailable"
    assert _flow(early,late[:-1])["reversal_context"]["status"]=="unavailable"
    assert _flow(early,[(6,103,1,"unknown")]+late[1:])["reversal_context"]["status"]=="unavailable"

def test_flow_ambiguous_timestamp_boundaries_are_not_ordered_by_id():
    early=[(1,100,10,"buy"),(1,101,10,"buy"),(3,103,10,"buy")]
    late=[(6,103,1,"buy"),(7,103,1,"buy"),(8,103,1,"buy")]
    assert _flow(early,late)["reversal_context"]["status"]=="unavailable"

def test_flow_nonconsecutive_or_unrelated_extreme_no_signal():
    early=[(1,100,10,"buy"),(2,101,10,"buy"),(3,103,10,"buy")]
    late=[(6,97,6,"buy"),(7,97,6,"buy"),(8,97,6,"buy")]
    r=_flow(early,late)["reversal_context"]
    assert r["absorption"] is None and r["exhaustion"] is None
