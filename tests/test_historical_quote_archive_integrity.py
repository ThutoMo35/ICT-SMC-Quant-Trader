"""Archive observation/count boundary; synthetic, checksummed files only."""
import hashlib
from datetime import datetime, timezone
from pathlib import Path
import zipfile
import json

import pytest
pytest.importorskip("numpy")
pytest.importorskip("pandas")
from scripts import historical_quote_exit_validation as diag

DAY, SYMBOL = "2024-03-11", "XRPUSDT"
ORIGIN = int(datetime.fromisoformat(DAY).replace(tzinfo=timezone.utc).timestamp()*1000)
HEADER = "event_time,transaction_time,best_bid_price,best_ask_price\n"


def archive(root, name, body):
    p = root / (name + ".zip")
    with zipfile.ZipFile(p, "w") as z:
        z.writestr(name + ".csv", body)
    (root/(p.name+".CHECKSUM")).write_text(f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}\n")


def setup(root, body):
    bars = []
    for i in range(96):
        t = ORIGIN+i*diag.MS
        bars.append(f"{t},100,101,99,100,10,{t+diag.MS-1},1000,10,5,500,0")
    archive(root,f"{SYMBOL}-15m-{DAY}","\n".join(bars)+"\n")
    archive(root,f"{SYMBOL}-bookTicker-{DAY}",body)


def quote(t, tx=None, bid=100, ask=100.05):
    return f"{t},{t if tx is None else tx},{bid},{ask}\n"


@pytest.mark.parametrize("body", [HEADER, "", " \n\n", HEADER+"\n\n"])
def test_empty_archive_never_becomes_observed_empty_day(tmp_path, body):
    setup(tmp_path,body)
    with pytest.raises(ValueError,match="empty quote archive"):
        diag.day_run(tmp_path,SYMBOL,DAY)


@pytest.mark.parametrize("body", [
    HEADER+quote(ORIGIN-10000), HEADER+quote(ORIGIN+86400000),
    HEADER+quote(ORIGIN-diag.MS)+quote(ORIGIN+86400001),
])
def test_no_in_day_event_means_archive_observation_unavailable(tmp_path,body):
    setup(tmp_path,body)
    with pytest.raises(ValueError,match="no in-day quote events"):
        diag.day_run(tmp_path,SYMBOL,DAY)


@pytest.mark.parametrize("body", [
    HEADER+quote(ORIGIN,tx=0), HEADER+quote(0), HEADER+quote(-1),
    HEADER+quote(ORIGIN,tx=ORIGIN+1), HEADER+quote(ORIGIN,bid=0),
    HEADER+quote(ORIGIN,bid=101,ask=100), HEADER+quote(ORIGIN,ask="inf"),
])
def test_malformed_observation_never_becomes_empty_day(tmp_path,body):
    setup(tmp_path,body)
    with pytest.raises(ValueError,match="malformed quote events"):
        diag.day_run(tmp_path,SYMBOL,DAY)


def test_real_no_signal_day_preserves_nonempty_archive_with_boundary_events(tmp_path,monkeypatch):
    # A transaction immediately before midnight may update the book just
    # after midnight. Do not assume the two dates or their partitions agree.
    setup(tmp_path,HEADER+quote(ORIGIN-10)+quote(ORIGIN+1,tx=ORIGIN-1)
          +quote(ORIGIN+86400000,tx=ORIGIN+86399999))
    monkeypatch.setattr(diag,"scan_bars",lambda bars: [])
    row=diag.day_run(tmp_path,SYMBOL,DAY)
    assert row["quote_updates"]==3 and row["in_day_quote_updates"]==1
    assert row["episodes"]==[] and row["bars"]==96
    result=diag.summarise([row],SYMBOL,expected_days=(DAY,),require_archive_counts=True)
    assert all(a["summary_status"]=="empty" and a["plan_coverage_verified"]
               and a["archive_counts_consistent"] for a in result.values())
    json.dumps(result,allow_nan=False)


def test_real_missing_episode_quotes_retained_when_day_observed(tmp_path,monkeypatch):
    setup(tmp_path,HEADER+quote(ORIGIN+1))
    from types import SimpleNamespace
    monkeypatch.setattr(diag,"scan_bars",lambda bars:[SimpleNamespace(detected_at=bars[20].timestamp,direction="bullish")])
    row=diag.day_run(tmp_path,SYMBOL,DAY)
    assert row["episodes"][0]["quotes"]==0
    result=diag.summarise([row],SYMBOL,expected_days=(DAY,),require_archive_counts=True)
    assert all(a["archive_counts_consistent"] and a["unavailable_episodes"]==1
               and a["trades"]==0 and a["summary_status"]=="valid" for a in result.values())


def counts():
    return dict(symbol=SYMBOL,day=DAY,episodes=[],quote_updates=5,in_day_quote_updates=4,
                bars=96,conflicts=0,event_time_reversals=0)


@pytest.mark.parametrize("key,value", [
    ("quote_updates",0),("quote_updates",-1),("quote_updates",True),("quote_updates",5.0),
    ("in_day_quote_updates",0),("in_day_quote_updates",6),("in_day_quote_updates",False),
    ("in_day_quote_updates",2.0),("bars",95),("bars",97),("bars",96.0),
    ("conflicts",-1),("conflicts",71),("conflicts",True),
    ("event_time_reversals",-1),("event_time_reversals",5),("event_time_reversals",False),
])
def test_corrupt_counts_fail_closed(key,value):
    row=counts()
    row[key]=value
    r=diag.summarise([row],SYMBOL,expected_days=(DAY,))
    assert all(a["summary_status"]=="invalid_history" and a["summary_reason"]=="invalid_archive_counts"
               and a["archive_counts_consistent"] is False and a["trades"] is None for a in r.values())


@pytest.mark.parametrize("key",["quote_updates","bars","conflicts","event_time_reversals","in_day_quote_updates"])
def test_partial_archive_counts_cannot_qualify(key):
    row=counts()
    del row[key]
    r=diag.summarise([row],SYMBOL,expected_days=(DAY,),require_archive_counts=True)
    assert all(a["summary_status"]=="invalid_history" and a["archive_counts_consistent"] is False for a in r.values())


def test_legacy_metadata_missing_new_count_is_unqualified():
    row=counts()
    del row["in_day_quote_updates"]
    r=diag.summarise([row],SYMBOL,expected_days=(DAY,))
    assert all(a["summary_status"]=="empty" and a["plan_coverage_verified"]
               and a["archive_counts_consistent"] is False for a in r.values())


def test_bare_date_plan_cannot_get_cli_archive_qualification():
    row=dict(symbol=SYMBOL,day=DAY,episodes=[])
    r=diag.summarise([row],SYMBOL,expected_days=(DAY,),require_archive_counts=True)
    assert all(a["summary_status"]=="invalid_history" and not a["archive_counts_consistent"] for a in r.values())
    r=diag.summarise([row],SYMBOL,expected_days=(DAY,))
    assert all(a["summary_status"]=="empty" and not a["archive_counts_consistent"] for a in r.values())


def test_scoped_episode_quote_sum_cannot_exceed_in_day_count():
    from test_historical_quote_exit_scope import event
    row=counts()
    row["episodes"]=[event(DAY)]
    row["quote_updates"]=row["episodes"][0]["quotes"]
    row["in_day_quote_updates"]=row["quote_updates"]-1
    r=diag.summarise([row],SYMBOL,expected_days=(DAY,),require_archive_counts=True)
    assert all(a["summary_status"]=="invalid_history" and a["summary_reason"]=="invalid_archive_counts" for a in r.values())


def test_mixed_old_and_new_day_receipts_not_qualified():
    row=counts()
    other=dict(counts(),day="2024-03-14")
    del other["in_day_quote_updates"]
    r=diag.summarise([row,other],SYMBOL,expected_days=(DAY,"2024-03-14"))
    assert all(a["summary_status"]=="empty" and not a["archive_counts_consistent"] for a in r.values())
    r=diag.summarise([row,other],SYMBOL,expected_days=(DAY,"2024-03-14"),require_archive_counts=True)
    assert all(a["summary_status"]=="invalid_history" for a in r.values())


def test_conflict_and_selected_episode_counts_share_candidate_bound():
    from test_historical_quote_exit_scope import event
    row=counts()
    row["episodes"]=[event(DAY)]
    row["in_day_quote_updates"]=row["quote_updates"]=row["episodes"][0]["quotes"]
    row["conflicts"]=70
    r=diag.summarise([row],SYMBOL,expected_days=(DAY,),require_archive_counts=True)
    assert all(a["summary_status"]=="invalid_history" for a in r.values())


def test_real_scored_episode_retains_all_quote_counts_and_metrics(tmp_path,monkeypatch):
    from types import SimpleNamespace
    from dataclasses import asdict
    from ict_smc_quant.quote_exit_replay import replay_episode
    start=ORIGIN+22*diag.MS
    end=start+4*diag.MS
    times=list(range(start,end+1,5000))
    bids=[100+i*.1/(len(times)-1) for i in range(len(times))]
    asks=[b+.05 for b in bids]
    setup(tmp_path,HEADER+quote(ORIGIN-1)+''.join(quote(t,bid=b,ask=a)
          for t,b,a in zip(times,bids,asks))+quote(ORIGIN+86400000))
    monkeypatch.setattr(diag,"scan_bars",lambda bars:[SimpleNamespace(detected_at=bars[20].timestamp,direction="bullish")])
    row=diag.day_run(tmp_path,SYMBOL,DAY)
    assert row["quote_updates"]==len(times)+2
    assert row["in_day_quote_updates"]==len(times)
    e=row["episodes"][0]
    assert e["quotes"]==len(times)
    expected=replay_episode(times,bids,asks,start_ms=start,end_ms=end,direction=1,atr=2.)
    # CSV binary64 conversion may differ at the last represented digit.
    for v,o in expected.items():
        assert e["results"][v]["status"]==o.status
        assert e["results"][v]["net_bps"]==pytest.approx(o.net_bps,abs=1e-9)
    r=diag.summarise([row],SYMBOL,expected_days=(DAY,),require_archive_counts=True)
    assert all(a["archive_counts_consistent"] and a["trades"]==1 for a in r.values())
