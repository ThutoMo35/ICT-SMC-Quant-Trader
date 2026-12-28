from dataclasses import replace
from datetime import datetime, timedelta, timezone
import json
import pytest
from ict_smc_quant.contracts import MarketBar
from ict_smc_quant.integrated_research import assess
from ict_smc_quant.supply_demand import zone_snapshot

T = datetime(2026, 1, 5, tzinfo=timezone.utc)
STEP = timedelta(minutes=15)


def series(extra=(), supply=False):
    rows = [(100,101,99,100)]*15+[(100.5,101,99.5,100),(100,104,100,103.5)]+list(extra)
    result = []
    for i,(o,h,l,c) in enumerate(rows):
        if supply:
            o,h,l,c = 200-o,200-l,200-h,200-c
        result.append(MarketBar("X","SIM","15m",T+i*STEP,T+(i+1)*STEP,o,h,l,c,5,"tick"))
    return result


def snapshot(b):
    return zone_snapshot(b, as_of=b[-1].received_at, cost_bps=2)


@pytest.mark.parametrize("supply", [True, False])
def test_zone_lifecycle(supply):
    b = series([(103,104,100,100),(100,104,99,103),(103,104,102,103),
                (103,104,100,102),(102,103,98,99),(99,104,98,103)], supply)
    assert not snapshot(b[:16])["zones"]
    for n, (state, visits) in enumerate([("fresh",0),("testing",1),("rejected",1),
                                         ("rejected",1),("rejected",2),("broken",2),
                                         ("broken",2)],17):
        z = snapshot(b[:n])["zones"][0]
        assert z["kind"] == ("supply" if supply else "demand")
        assert z["available_at"] == b[16].received_at.isoformat()
        assert z["status"] == state and z["valid"] == (state!="broken")
        assert z["visits"] == visits and z["volume_ratio"] is None
        if n==17:
            assert z["room_after_cost_bps"] == pytest.approx(25000/b[16].close-2)


def test_expiry_staleness_and_timing():
    b = series([(103,104,102,103)]*64)
    assert snapshot(b)["zones"][0]["status"] == "expired"
    assert snapshot(b[:-1])["zones"][0]["valid"]
    assert not zone_snapshot(b[:-1],as_of=b[-1].received_at)["zones"][0]["valid"]
    for bad in [replace(b[-1], is_closed=False),replace(b[-1], venue="OTHER"),
                replace(b[-1],received_at=b[-1].received_at+STEP)]:
        with pytest.raises(ValueError):
            zone_snapshot(b[:-1]+[bad],as_of=b[-1].received_at)
    with pytest.raises(ValueError):
        snapshot(b[:20]+b[21:])


def test_snapshot_in_assessment():
    b = [replace(x,volume_type="exchange_traded") for x in series([(103,104,102,103)]*28)]
    result = assess(b,as_of=b[-1].received_at)
    d = result["technical"]["supply_demand"]
    assert d["zones"][0]["volume_ratio"] == 1
    assert d["execution_authorized"] is result["execution_authorized"] is False
    assert json.loads(json.dumps(d)) == d


def test_no_gap_or_weak_displacement():
    b = series()
    assert not snapshot(b[:-1]+[replace(b[-1],open=102,low=102,close=105,high=106)])["zones"]
    assert not snapshot(b[:-1]+[replace(b[-1],close=101.5)])["zones"]
