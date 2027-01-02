from dataclasses import replace
from datetime import datetime, timedelta, timezone
import math

import pytest
from ict_smc_quant.contracts import MarketBar
from ict_smc_quant.fvg_displacement import assess_fvg_displacement
from ict_smc_quant.portable_structure import observe_structure
from ict_smc_quant.scanner import scan_bars

START=datetime(2024,1,1,tzinfo=timezone.utc)
STEP=timedelta(minutes=15)


def series(direction=1,middle_large=True,third_large=False,opposed=False):
    def bar(i,o,h,l,c):
        if direction==-1:o,h,l,c=200-o,200-l,200-h,200-c
        t=START+i*STEP
        return MarketBar("EURUSD","fixture","M15",t,t+STEP,o,h,l,c,1,"tick")
    rows=[bar(i,100,101,99,100) for i in range(19)]
    # Candle 18 high=101. Candle 19 is the middle, candle 20 confirms the gap.
    mid=(100,106,100,105.5) if middle_large else (105,106,104,105.1)
    if opposed:mid=(105.5,106,100,100)
    last=(104,111,103,110) if third_large else (104,105,103,104.2)
    return rows+[bar(19,*mid),bar(20,*last),bar(21,104,105,103,104)]


@pytest.mark.parametrize("side",[1,-1])
def test_middle_strong_third_weak_and_exact_atr(side):
    rows=series(side)
    result=assess_fvg_displacement(rows)
    o=next(x for x in result if x.geometry.detected_at==rows[20].timestamp)
    assert o.middle.qualifies and not o.third.qualifies
    assert o.middle.reference_at==rows[19].timestamp and o.third.reference_at==rows[20].timestamp
    assert o.middle.atr==pytest.approx((13*2+6)/14)
    assert o.middle.signed_body==pytest.approx(5.5)
    assert o.middle.ratio==pytest.approx(5.5/o.middle.atr)
    assert o.geometry.direction==("bullish" if side==1 else "bearish")
    assert o.geometry.available_at==rows[20].received_at
    assert not o.execution_authorized


@pytest.mark.parametrize("side",[1,-1])
def test_third_strong_middle_weak(side):
    rows=series(side,middle_large=False,third_large=True)
    o=next(x for x in assess_fvg_displacement(rows) if x.geometry.detected_at==rows[20].timestamp)
    assert not o.middle.qualifies and o.third.qualifies


def test_opposing_middle_rejected_even_when_large():
    rows=series(opposed=True)
    o=next(x for x in assess_fvg_displacement(rows) if x.geometry.detected_at==rows[20].timestamp)
    assert o.middle.signed_body<0 and abs(o.middle.ratio)>.8 and not o.middle.qualifies


def test_middle_never_uses_third_range_and_prefix_stable():
    rows=series()
    alt=rows.copy()
    alt[20]=replace(alt[20],high=150)
    a=assess_fvg_displacement(rows)
    b=assess_fvg_displacement(alt)
    first=lambda xs:next(x for x in xs if x.geometry.detected_at==rows[20].timestamp)
    assert first(a).middle==first(b).middle
    assert first(a).third.atr!=first(b).third.atr
    assert assess_fvg_displacement(rows[:21])==tuple(x for x in a if x.geometry.detected_at<=rows[20].timestamp)
    assert assess_fvg_displacement(rows[:18]+rows[19:])==()


def test_equal_gap_boundary_rejected_and_delayed_receipt_preserved():
    rows=series()
    rows[0]=replace(rows[0],received_at=rows[21].received_at)
    r=next(x for x in assess_fvg_displacement(rows) if x.geometry.detected_at==rows[20].timestamp)
    assert r.geometry.available_at>=rows[0].received_at
    rows[20]=replace(rows[20],low=rows[18].high)
    assert not any(x.geometry.detected_at==rows[20].timestamp for x in assess_fvg_displacement(rows))


def test_same_geometry_volume_invariance_and_protected_scanner_unchanged():
    rows=series()
    before=scan_bars(rows)
    a=assess_fvg_displacement(rows)
    b=assess_fvg_displacement(replace(x,volume_type="exchange_traded",volume=123) for x in rows)
    assert [(x.geometry.observation_id,x.middle,x.third) for x in a]==[(x.geometry.observation_id,x.middle,x.third) for x in b]
    assert tuple(x.geometry for x in a)==tuple(x for x in observe_structure(rows) if x.pattern=="fvg_continuation")
    assert scan_bars(rows)==before


def test_invalid_bars_fail_closed():
    rows=series()
    with pytest.raises(ValueError):
        assess_fvg_displacement(rows[:-1]+[replace(rows[-1],is_closed=False)])


def test_zero_middle_atr_and_exact_threshold_guard():
    from ict_smc_quant.fvg_displacement import _displacement
    rows=series()
    rows[19]=replace(rows[19],open=100,low=100,high=104,close=104)
    at_threshold=_displacement(rows,[5.]*len(rows),19,"bullish")
    assert at_threshold.ratio==pytest.approx(.8) and at_threshold.qualifies
    assert not _displacement(rows,[0.]*len(rows),19,"bullish").qualifies
    assert _displacement(rows,[1e308]*len(rows),19,"bullish").ratio is None
    flat=[replace(x,open=100,high=100,low=100,close=100) for x in rows[:20]]
    gap=replace(rows[20],open=102,low=102,high=104,close=103)
    o=assess_fvg_displacement(flat+[gap])[0]
    assert o.middle.atr is None and not o.middle.qualifies
