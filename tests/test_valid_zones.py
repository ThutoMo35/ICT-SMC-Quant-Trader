from dataclasses import replace
from datetime import datetime,timedelta,timezone
import pytest
from ict_smc_quant.contracts import MarketBar
from ict_smc_quant.entry_context import entry_context,validate_zone_entry

T=datetime(2026,1,1,tzinfo=timezone.utc)
STEP=timedelta(minutes=15)

def bars(prices, bearish=False):
    if bearish: prices=[(200-o,200-l,200-h,200-c) for o,h,l,c in prices]
    return [MarketBar("X","SIM","15m",T+i*STEP,T+(i+1)*STEP,*row) for i,row in enumerate(prices)]

BASE=[(100,101,99,100)]*20+[(100,101,99,99.5),(99.5,105,99.2,104.5),(104.5,106,103,105)]

@pytest.mark.parametrize("bearish",[False,True])
def test_displaced_gap_and_block_confirm_and_protect(bearish):
    z=entry_context(bars(BASE,bearish))
    assert {x["kind"] for x in z}=={"fvg","order_block"}
    gap=next(x for x in z if x["kind"]=="fvg")
    block=next(x for x in z if x["kind"]=="order_block")
    assert gap["status"]==block["status"]=="fresh"
    assert block["confirming_fvg"]==gap["source"]
    assert block["structure_break"] and gap["displacement_atr"]>.8
    side="sell" if bearish else "buy"
    entry=(gap["low"]+gap["high"])/2
    stop=gap["high"]+1 if bearish else gap["low"]-1
    assert validate_zone_entry(z,side=side,entry=entry,stop=stop)["status"]=="qualified"
    assert validate_zone_entry(z,side=side,entry=entry,stop=entry)["status"]=="abstain"
    assert validate_zone_entry(z,side="buy" if bearish else "sell",entry=entry,stop=stop)["status"]=="abstain"

def test_gap_lifecycle_and_no_implicit_inversion():
    z=entry_context(bars(BASE+[(105,105,102,103)]))
    gap=next(x for x in z if x["kind"]=="fvg")
    assert gap["status"]=="touched" and gap["penetration"]==.5 and gap["remaining_high"]==102
    assert validate_zone_entry([gap],side="buy",entry=102.5,stop=100)["status"]=="abstain"
    z=entry_context(bars(BASE+[(105,105,101,103)]))
    assert next(x for x in z if x["kind"]=="fvg")["status"]=="mitigated"
    z=entry_context(bars(BASE+[(105,105,98,98.5)]))
    assert all(x["status"]=="invalidated" for x in z)
    assert all(x["direction"]=="bullish" for x in z)

def test_unconfirmed_gap_and_premature_data_rejected():
    rows=bars(BASE)
    assert entry_context(rows,as_of=rows[-2].received_at)==[]
    assert entry_context(rows[:-1])==[]
    late=replace(rows[-1],received_at=rows[-1].received_at+STEP)
    assert entry_context(rows[:-1]+[late],as_of=rows[-1].received_at)==[]
    with pytest.raises(ValueError):entry_context(rows[:-1]+[replace(rows[-1],received_at=rows[-1].timestamp)])
    with pytest.raises(ValueError):entry_context(rows[:18]+rows[19:])
    with pytest.raises(ValueError):entry_context(rows[:-1]+[replace(rows[-1],venue="OTHER")])

def test_weak_middle_candle_does_not_count():
    prices=BASE[:20]+[(100,101,99,99.5),(104,105,103,104.1),(104.5,106,103,105)]
    assert not entry_context(bars(prices))

def test_valid_gap_without_structure_break_not_order_block():
    prices=[(100,108,99,100)]+[(100,106,99,100)]*19+[(100,101,99,99.5),(99.5,105,99.2,104.5),(104.5,106,103,105)]
    z=entry_context(bars(prices))
    assert all(x["kind"]!="order_block" for x in z)

def test_expiry_and_future_invariance():
    rows=bars(BASE+[(105,106,104,105)]*4)
    prefix=rows[:23]
    assert entry_context(rows,as_of=prefix[-1].received_at)==entry_context(prefix)
    assert all(x["status"]=="expired" for x in entry_context(rows,max_age=2))

def test_price_jump_is_not_a_displacement_through_gap():
    prices=BASE[:20]+[(100,101,99,99.5),(104,107,103.9,106.5),(106.5,108,105.5,107)]
    assert not entry_context(bars(prices))
