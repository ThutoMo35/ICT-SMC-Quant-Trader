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
