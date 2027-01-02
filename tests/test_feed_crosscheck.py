from datetime import datetime,timedelta,timezone
from dataclasses import replace
import pytest
from ict_smc_quant.contracts import MarketBar
from ict_smc_quant.feed_crosscheck import compare_feeds,latest_crosscheck
T=datetime(2026,1,1,tzinfo=timezone.utc);STEP=timedelta(minutes=15)
def bars(venue):
    return [MarketBar("EURUSD",venue,"15m",T+i*STEP,T+(i+1)*STEP,1+i/100,1.01+i/100,.99+i/100,1+i/100) for i in range(4)]
def test_exact_overlap_and_no_common_interval_crossing():
    a,b=bars("A"),bars("B")
    r=compare_feeds(a,b[1:],as_of=T+4*STEP,primary_market="spot_fx",reference_market="spot_fx",tolerance_bps=3)
    assert r["matched"]==3 and r["primary_only"]==1 and r["within_tolerance"]==3
    assert r["contiguous_return_pairs"]==2 and not r["execution_authorized"]
def test_missing_and_unverified_reference_abstains():
    a,b=bars("A"),bars("B")
    kw=dict(as_of=T+4*STEP,primary_market="spot_fx",reference_market="spot_fx",tolerance_bps=3)
    assert latest_crosscheck(a,b[:-1],**kw)["status"]=="abstain"
    assert latest_crosscheck(a,b,**kw,timestamp_verified=False)["status"]=="abstain"
    assert latest_crosscheck(a,a,**kw)["status"]=="abstain"
    assert latest_crosscheck(a,b,**kw)["status"]=="shadow_corroborated"
    with pytest.raises(ValueError):compare_feeds(a,b,**{**kw,"reference_market":"spot_gold"})
def test_disagreement_and_delayed_availability():
    a,b=bars("A"),bars("B");b[-1]=replace(b[-1],close=1.035)
    kw=dict(as_of=T+4*STEP,primary_market="spot_fx",reference_market="spot_fx",tolerance_bps=3)
    assert latest_crosscheck(a,b,**kw)["status"]=="abstain"
    b[-1]=replace(b[-1],received_at=T+5*STEP)
    with pytest.raises(ValueError):latest_crosscheck(a,b,**kw)
