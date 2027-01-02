from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest
from ict_smc_quant.contracts import MarketBar, SetupCandidate
from ict_smc_quant.scanner import scan_bars
from ict_smc_quant.portable_structure import observe_structure

BASE = datetime(2024, 1, 1, tzinfo=timezone.utc)
STEP = timedelta(minutes=15)


def bars(direction=1, volume_type="tick", volume=10):
    def bar(i, o, h, l, c):
        if direction == -1:
            o, h, l, c = 200-o, 200-l, 200-h, 200-c
        t = BASE + i*STEP
        return MarketBar("EURUSD", "fixture", "M15", t, t+STEP,
                         o,h,l,c,volume,volume_type)
    return [bar(i,100,101,99,100) for i in range(19)] + [
        bar(19,100,103,100,102),bar(20,102,104,102,103),
        bar(21,103,105,103,104.5),bar(22,104,105,103,104)]


@pytest.mark.parametrize("direction", [1,-1])
def test_geometry_not_gated_by_volume(direction):
    src = bars(direction)
    variants = [observe_structure([replace(b,volume_type=t,volume=v) for b in src])
                for t,v in [("tick",10),("exchange_traded",10),("unknown",0),("exchange_traded",0)]]
    assert variants[0]
    signature = lambda xs: [(x.observation_id,x.pattern,x.direction,x.price_score,x.zone) for x in xs]
    assert all(signature(x)==signature(variants[0]) for x in variants)
    assert {x.pattern for x in variants[0]} == {"fvg_continuation","bos_continuation"}
    assert all(x.direction == ("bullish" if direction==1 else "bearish") for x in variants[0])
    assert all(not isinstance(x,SetupCandidate) and not x.execution_authorized for x in variants[0])
    assert {x.volume_type for x in variants[2]} == {"unknown"}
    # Old exchange-traded eligibility is more generous; untouched.
    assert len(scan_bars(src)) < len(scan_bars([replace(b,volume_type="exchange_traded") for b in src]))
    assert scan_bars(src) == scan_bars(src)


def test_strict_gap_and_close_not_equal():
    src = bars()
    at = src[20].timestamp
    assert any(x.pattern=="fvg_continuation" and x.detected_at==at for x in observe_structure(src))
    src[20] = replace(src[20],low=101,close=103)
    assert not any(x.pattern=="fvg_continuation" and x.detected_at==at for x in observe_structure(src))
    src[20] = replace(src[20],open=102,low=101,close=103)
    assert not any(x.pattern=="bos_continuation" and x.detected_at==at for x in observe_structure(src))


def test_availability_and_prefix_and_gap():
    src = bars()
    src[0] = replace(src[0],received_at=src[21].timestamp+STEP)
    full = observe_structure(src)
    assert observe_structure(src[:21]) == tuple(x for x in full if x.detected_at<=src[20].timestamp)
    assert all(x.available_at>=x.detected_at+STEP for x in full)
    assert all(x.available_at>=src[0].received_at for x in full if x.detected_at==src[20].timestamp)
    assert observe_structure(src[:18]+src[19:]) == ()


@pytest.mark.parametrize("change", [
    {"is_closed":False},{"instrument":"OTHER"},{"venue":"other"},
    {"timeframe":"M5"},{"open":0,"low":0},
    {"timestamp":BASE+STEP}, {"timestamp":BASE+22*STEP+timedelta(seconds=1),
                              "received_at":BASE+24*STEP},
])
def test_invalid_scope_fails_closed(change):
    src = bars()
    src[-1] = replace(src[-1],**change)
    with pytest.raises(ValueError):
        observe_structure(src)


def test_replay_quote_sides_delayed_receipts_and_no_overlap():
    import sys
    from pathlib import Path
    from math import log
    from ict_smc_quant.tick_data import TickQuote
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
    try:
        from portable_structure_development import quote_bars, replay, summarize
    finally:
        sys.path.pop(0)
    def quotes(n):
        for i in range(n*30):
            yield TickQuote("EURUSD","fixture",BASE+timedelta(seconds=30*i),
                            100.,101.,0.,0.,i,"0"*64)
    qb,count,dropped = quote_bars(quotes(28))
    assert count==840 and dropped==0 and len(qb)==28
    series = tuple(q.bar for q in qb)
    by_time = {q.bar.timestamp:q for q in qb}
    for direction in ("bullish","bearish"):
        selected = [(series[20].timestamp,direction,series[20].timestamp+STEP),
                    (series[21].timestamp,direction,series[21].timestamp+STEP)]
        assert replay(series,by_time,selected)==pytest.approx([log(100/101)])
        assert replay(series,by_time,[(series[20].timestamp,direction,series[23].timestamp)])==[]
    assert summarize([],6)["log_return_pf"] is None
    assert summarize([.001],6)["pf_status"]=="no_losses"
    # A missing stretch inside a bar excludes it before geometry warmup.
    qb,_,dropped=quote_bars(q for q in quotes(28) if not 25*30+4 <= q.sequence <= 25*30+7)
    assert dropped==1 and len(qb)==27
