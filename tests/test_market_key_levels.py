"""Point-in-time key levels reuse confirmed structure and session evidence."""
from dataclasses import replace
from datetime import datetime,timedelta,timezone
from math import sin,pi,isfinite
import pytest
from ict_smc_quant.contracts import MarketBar
from ict_smc_quant.structure_context import top_down_context,structure

T=datetime(2026,1,5,12,tzinfo=timezone.utc)
STEP=timedelta(minutes=15)


def series(tf,step,n=41,*,end=T):
    out=[]
    for i in range(n):
        opened=end-(n-i)*step
        v=100+2*sin(i*pi/4)
        out.append(MarketBar("X","SIM",tf,opened,opened+step,v,v+1,v-1,v))
    return out


def test_top_down_marks_closed_levels_and_preserves_scope():
    m=series("M15",STEP,n=80)
    frames={"D1":series("D1",timedelta(days=1)),"H4":series("H4",timedelta(hours=4)),
            "H1":series("H1",timedelta(hours=1)),"M30":series("M30",timedelta(minutes=30))}
    r=top_down_context(m,as_of=T,higher_timeframes=frames)
    levels=r["market_key_levels"]
    assert levels["status"]=="observed" and not levels["execution_authorized"]
    assert levels["instrument"]=="X" and levels["venue"]=="SIM"
    assert levels["reference_price"]==m[-1].close
    assert levels["included_timeframes"]==["D1","H4","H1","M30","M15"]
    for tf,frame in r["timeframes"].items():
        assert {x["kind"] for x in frame["key_level_sources"]}>={"closed_candle_high","closed_candle_low","rolling_high","rolling_low","swing_high","swing_low"}
        assert all(datetime.fromisoformat(x["available_at"])<=T for x in frame["key_level_sources"])
    assert any("session_opening_high" in x["source_kinds"] for x in levels["levels"])
    assert any(len(x["timeframes"])>1 for x in levels["levels"])
    assert [x["rank"] for x in levels["levels"]]==list(range(1,len(levels["levels"])+1))
    assert all(x["low"]<=x["high"] and x["distance_atr"]>=0 and not x["execution_authorized"] for x in levels["levels"])
    assert levels["nearest_above"] is not None and levels["nearest_below"] is not None
    assert levels["nearest_above"]["low"]>m[-1].close>levels["nearest_below"]["high"]
    # A future candle must not alter any source or rank.
    future=replace(frames["H1"][-1],timestamp=T,received_at=T+timedelta(hours=1),high=1000)
    frames["H1"].append(future)
    assert top_down_context(m,as_of=T,higher_timeframes=frames)["market_key_levels"]==levels


def test_stale_or_insufficient_frames_do_not_contribute():
    m=series("M15",STEP)
    frames={"H4":series("H4",timedelta(hours=4),end=T-timedelta(hours=8)),
            "H1":series("H1",timedelta(hours=1),n=2)}
    r=top_down_context(m,as_of=T,higher_timeframes=frames)
    levels=r["market_key_levels"]
    assert levels["included_timeframes"]==["M15"]
    assert "H4" in levels["excluded_timeframes"] and "H1" in levels["excluded_timeframes"]
    assert all(x["timeframes"]==["M15"] for x in levels["levels"])
    s=top_down_context(m,as_of=T+2*STEP,higher_timeframes=frames)["market_key_levels"]
    assert s["status"]=="unavailable" and not s["levels"]


def test_zero_atr_returns_unavailable_without_breaking_structure():
    m=[replace(x,open=100,high=100,low=100,close=100) for x in series("M15",STEP)]
    result=top_down_context(m,as_of=T)
    assert result["market_key_levels"]["status"]=="unavailable"
    assert result["timeframes"]["M15"]["status"]=="shadow"
    assert result["execution_authorized"] is False


def test_source_availability_and_delayed_pivot_never_backdated():
    m=series("M15",STEP)
    delayed=replace(m[10],received_at=T)
    m[10]=delayed
    s=structure(m,as_of=T,timeframe="M15")
    nearby=[v for v in s["key_level_sources"] if v["kind"] in {"swing_high","swing_low"} and
            abs((datetime.fromisoformat(v["origin_utc"])-delayed.timestamp)/STEP)<=2]
    assert nearby and all(datetime.fromisoformat(v["available_at"])==T for v in nearby)
    # All key level analytics must be available only with the window receipt.
    assert datetime.fromisoformat(s["available_at"])==T


def source(tf,kind,role,price,at,origin=None):
    return dict(timeframe=tf,kind=kind,role=role,price=price,
                origin_utc=(origin or at).isoformat(),available_at=at.isoformat())


def test_cluster_complete_link_alias_dedup_and_retrospective_reactions():
    from ict_smc_quant.market_key_levels import analyze_levels
    known=T-4*STEP
    # One cluster (100,100.08), not a transitive chain via 100.16.
    sources=[source("D1","swing_high","resistance",100,known),
             source("D1","rolling_high","resistance",100,known),
             source("H4","swing_high","resistance",100.08,known),
             source("H1","swing_high","resistance",100.16,known)]
    # Pre-confirmation candle must not count; beyond level and close below
    # is a wick sweep, then close through level is a distinct break.
    def bar(i,o,h,l,c):
        at=T-(5-i)*STEP
        return MarketBar("X","SIM","M15",at,at+STEP,o,h,l,c)
    b=[bar(0,99,101,98,99),bar(1,99,100.4,98,99),
       bar(2,99,101,98,101),bar(3,101,101.5,100.5,101),bar(4,101,101.5,100.5,101)]
    r=analyze_levels(sources,b,as_of=T,atr=1,instrument="X",venue="SIM",
                     included=["D1","H4","H1","M15"],excluded={})
    assert r["status"]=="observed" and len(r["levels"])==2
    x=r["levels"][0]
    assert (x["low"],x["high"])==(100,100.08)
    assert x["timeframes"]==["D1","H4"] and x["distinct_origin_count"]==2
    assert x["touch_bars"]==2 and x["reaction_counts"]["sweep_above"]==1
    assert x["reaction_counts"]["close_break_above"]==1
    assert x["eligible_bars"]==4 and x["last_reaction"]=="close_break_above"
    assert x["distance_atr"]==pytest.approx(101-100.08)
    assert all(isfinite(v["distance_bps"]) for v in r["levels"])
    # A later receipt makes the cluster observation retrospective only;
    # cannot count earlier reaction bars before the second source existed.
    sources[2]=source("H4","swing_high","resistance",100.08,T)
    r=analyze_levels(sources,b,as_of=T,atr=1,instrument="X",venue="SIM",
                     included=["D1","H4","H1","M15"],excluded={})
    assert r["levels"][0]["touch_bars"]==0
    assert r["levels"][0]["eligible_bars"]==0


def test_reject_cross_scope_future_or_discontinuous_analytics():
    from ict_smc_quant.market_key_levels import analyze_levels
    b=series("M15",STEP)
    valid=[source("H1","swing_high","resistance",100,T-STEP)]
    kw=dict(as_of=T,atr=1,instrument="X",venue="SIM",included=["H1","M15"],excluded={})
    for rows,srcs in [(b,[source("H1","swing_high","resistance",100,T+STEP)]),
                      ([*b[:-1],replace(b[-1],venue="OTHER")],valid),([*b[:5],*b[6:]],valid)]:
        with pytest.raises(ValueError):
            analyze_levels(srcs,rows,**kw)


def test_late_higher_timeframe_receipt_controls_level_review_availability():
    m=series("M15",STEP)
    h=series("H1",timedelta(hours=1))
    later=T+timedelta(seconds=5)
    h[-1]=replace(h[-1],received_at=later)
    a=top_down_context(m,as_of=T,higher_timeframes={"H1":h})["market_key_levels"]
    assert "H1" not in a["included_timeframes"]
    b=top_down_context(m,as_of=later,higher_timeframes={"H1":h})["market_key_levels"]
    assert "H1" in b["included_timeframes"]
    assert b["available_at"]==later.isoformat()
    assert all(x["eligible_bars"]==0 for x in b["levels"] if x["latest_source_available_at"]==later.isoformat())


def test_bundled_task_reuses_levels_and_reports_no_authority():
    from ict_smc_quant.replay import run_bundled_top_down_diagnostic
    import json
    r=run_bundled_top_down_diagnostic()
    k=r["market_key_levels"]
    assert k["status"]=="observed" and k["level_count"]>=k["reported_count"]>0
    assert k["instrument"]=="BTCUSDT" and not k["execution_authorized"]
    assert k["reported_count"]<=32 and k["retrospective_band_only"]
    json.dumps(k,allow_nan=False)
