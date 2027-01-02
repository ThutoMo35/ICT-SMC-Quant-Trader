"""Synthetic source coverage and actual linked detector integration."""
from dataclasses import replace
from datetime import datetime,timedelta,timezone
import pytest
from ict_smc_quant.poi_development import ArchiveQuotes,build_frames,evaluate_pair,summarize,SCENARIOS
from ict_smc_quant.tick_data import TickQuote
from test_poi_sequence import fixture

UTC=timezone.utc
START=datetime(2024,1,2,tzinfo=UTC)

def quote(t,i,bid=100,ask=100.01):
    return TickQuote("XAUUSD","fixture",t,bid,ask,0,0,i,"a"*64)

def archive(rows,start=START,end=START+timedelta(minutes=15)):
    return ArchiveQuotes(rows,instrument="XAUUSD",venue="SIM",source_id="fixture",
                         file_sha256="a"*64,start=start,end=end)

def series(offsets,start=START):
    return [quote(start+timedelta(seconds=s),i,100+i/100,100.01+i/100) for i,s in enumerate(offsets)]

def test_only_full_causal_bid_bins_and_no_synthetic_higher_bar():
    # Three consecutive M5 bars; the final quote in first is before its close.
    a=archive(series(range(0,900,30)))
    frames=build_frames(a)
    assert len(frames["M5"])==3 and len(frames["M15"])==1
    bar=frames["M5"][0]; assert bar.open==100 and bar.close==100.09
    assert bar.high==100.09 and bar.received_at==START+timedelta(minutes=5)
    assert bar.volume_type=="unknown"
    # A cross-boundary gap >60 seconds invalidates the next bin, but not
    # the prior bin using only information available at its close.
    missing=[s for s in range(0,900,30) if s not in (270,300)]
    b=build_frames(archive(series(missing)))
    assert [x.timestamp.minute for x in b["M5"]]==[0,10]
    assert not b["M15"]

def test_gap_and_missing_quote_do_not_fill_forward():
    a=archive(series([0,30,90,180,240,270,600,660,720,780,840]))
    frames=build_frames(a)
    assert not frames["M15"]
    out=evaluate_pair(a,frames,"H1","M5")
    assert out["summary"]["calendar_closes"]==3
    assert out["summary"]["dispositions"]=={"missing_lower_bar":3}
    assert out["summary"]["scenarios"]["base"]["own_closed"]["mean_net_bps"] is None

@pytest.mark.parametrize("kind",["order","scope","same_ms","outside"])
def test_archive_integrity(kind):
    rows=series([0,30,60])
    if kind=="order":rows[1]=replace(rows[1],sequence=3)
    if kind=="scope":rows[1]=replace(rows[1],source_file_sha256="b"*64)
    if kind=="same_ms":rows[1]=replace(rows[1],timestamp=rows[0].timestamp)
    if kind=="outside":rows[2]=replace(rows[2],timestamp=START+timedelta(minutes=15))
    with pytest.raises(ValueError):archive(rows)

def test_real_detector_and_four_matched_replays():
    h,l,t=fixture()
    prices=[(0,103.5,103.51),(1,100.97,100.98),(2,108.7,108.71)]
    rows=[quote(t+timedelta(seconds=s),i,b,a) for i,(s,b,a) in enumerate(prices)]
    a=archive(rows,t-timedelta(minutes=15),t+timedelta(minutes=15))
    out=evaluate_pair(a,{"H4":h,"M15":l},"H4","M15")
    first=out["rows"][0]
    assert first["status"]=="replay",first
    assert set(first["scenarios"])==set(SCENARIOS)
    assert out["summary"]["matched_closed_count"]==1
    assert first["scenarios"]["cost_stress"]["net_r"]<first["scenarios"]["base"]["net_r"]
    assert out["rows"][1]["status"]=="missing_lower_bar"
    assert all(not first["scenarios"][k]["actual_fill_observed"] for k in SCENARIOS)

def test_stale_anchor_first_sequence_is_not_retried():
    h,l,t=fixture()
    a=archive([quote(t+timedelta(seconds=6),0,103.5,103.51)],t-timedelta(minutes=15),t+timedelta(minutes=15))
    out=evaluate_pair(a,{"H4":h,"M15":l},"H4","M15")
    assert out["rows"][0]["status"]=="missing_fresh_anchor"
    assert out["summary"]["replay_episodes"]==0

def test_scenario_intersection_never_treats_withdrawal_as_return():
    closed=dict(status="target",net_bps=10,net_r=1)
    open_={"status":"unresolved_position","net_bps":None,"net_r":None}
    rows=[dict(status="replay",scenarios={name:closed for name in SCENARIOS}),
          dict(status="replay",scenarios={name:closed if name=="base" else open_ for name in SCENARIOS}),
          dict(status="abstain",reason="warmup")]
    s=summarize(rows)
    assert s["replay_episodes"]==2 and s["matched_closed_count"]==1
    assert s["scenarios"]["base"]["own_closed"]["trades"]==2
    assert s["scenarios"]["base"]["matched_closed"]["trades"]==1
    assert s["scenarios"]["spread_stress"]["own_closed"]["trades"]==1
    assert s["scenarios"]["spread_stress"]["own_closed"]["profit_factor"] is None

def test_missing_anchor_unique_sequence_is_consumed_permanently():
    h,l,t=fixture()
    later=t+timedelta(minutes=15)
    l=[*l,replace(l[-1],timestamp=t,received_at=later)]
    a=archive([quote(t+timedelta(seconds=6),0,103.5,103.51),quote(later,1,103.5,103.51)],
              t-timedelta(minutes=15),later+timedelta(minutes=15))
    out=evaluate_pair(a,{"H4":h,"M15":l},"H4","M15")
    assert out["rows"][0]["status"]=="missing_fresh_anchor"
    assert out["rows"][1]["status"]=="duplicate_sequence"
    assert out["summary"]["replay_episodes"]==0

def test_common_overlap_grid_and_no_future_bars(monkeypatch):
    import ict_smc_quant.poi_development as driver
    h,l,t=fixture()
    later=t+timedelta(minutes=15)
    l=[*l,replace(l[-1],timestamp=t,received_at=later)]
    a=archive([quote(t,0,103.5,103.51),quote(later,1,103.5,103.51)],
              t-timedelta(minutes=15),later+timedelta(minutes=15))
    def detector(higher,lower,*,as_of,higher_tf,lower_tf,quote=None,**kwargs):
        assert max(b.received_at for b in lower)<=as_of
        return dict(status="shadow_sequence",sequence_id=lower[-1].received_at.isoformat(),
                    entry_midpoint=101,protection_review={"status":"shadow_protection"})
    def replay(*args,**kwargs):
        return dict(status="expired",net_r=None,net_bps=None)
    monkeypatch.setattr(driver,"poi_entry_sequence",detector)
    monkeypatch.setattr(driver,"replay_poi_limit",replay)
    out=evaluate_pair(a,{"H4":h,"M15":l},"H4","M15")
    assert out["rows"][0]["status"]=="replay" and out["rows"][1]["status"]=="overlapping_episode"
    assert all(v["own_closed"]["trades"]==0 for v in out["summary"]["scenarios"].values())
