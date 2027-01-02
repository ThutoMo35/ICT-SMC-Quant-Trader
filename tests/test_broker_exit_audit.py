from datetime import datetime, timedelta, timezone
from dataclasses import replace
import pytest

from ict_smc_quant.broker_exit_audit import audit_exit, read_export
from ict_smc_quant.tick_data import TickQuote
from ict_smc_quant.execution_engine import ExecutionEngine, Intent
from ict_smc_quant.order_simulation import Quote
from ict_smc_quant.reservations import ReservationBook
from test_risk_boundary import S, P, L, T

BASE = datetime(2026, 1, 1, tzinfo=timezone.utc)

def tick(sec, bid, ask, seq):
    return TickQuote("FX", "fixture", BASE+timedelta(seconds=sec), bid, ask, 0, 0, seq, "a"*64)

def review(ticks, **kw):
    inputs = dict(symbol="FX", side="sell", opened_at=BASE,
                  closed_at=BASE+timedelta(seconds=10), target=98, entry=100,
                  actual_close=99, initial_stop=102)
    inputs.update(kw)
    return audit_exit(ticks, **inputs)

def test_sell_bid_only_is_not_tp_and_gap_is_not_completeness():
    r=review([tick(1,97.9,98.1,1),tick(2,98.2,98.3,2)])
    assert r["status"]=="bid_only_target_observed"
    assert r["first_target_crossing"] is None
    assert r["first_bid_only_crossing"]["ask"]==98.1
    assert r["gap_threshold_met"] and not r["quote_history_complete_verified"]
    assert not r["broker_fault_established"] and not r["order_authority"]

def test_executable_crossing_exact_and_same_ms_order():
    r=review([tick(1,97.9,98.1,1),tick(1,97.8,98,2)])
    assert r["status"]=="executable_target_observed"
    assert r["first_target_crossing"]["ask"]==98
    assert not r["actual_fill_verified"]

def test_buy_stop_and_target_use_bid():
    r=review([tick(1,99,100,1),tick(2,100.9,101.1,2),tick(3,101,101.1,3)],
             side="buy", target=101, initial_stop=99)
    assert r["first_stop_crossing"]["bid"]==99
    assert r["first_target_crossing"]["bid"]==101

def test_stop_change_not_retroactive_and_boundary_ticks_excluded():
    r=review([tick(0,90,90,0),tick(1,100.8,101,1),tick(2,100.8,101,2),
              tick(3,100.8,101,3),tick(10,90,90,4)],
             stop_changes=[(BASE+timedelta(seconds=2),100.9)])
    assert r["status"]=="no_target_observed"
    assert r["ambiguous_stop_change_ticks"]==1
    assert r["first_stop_crossing"]["timestamp"]==(BASE+timedelta(seconds=3)).isoformat()
    assert r["observed_ticks"]==3

def test_gap_and_mixed_identity_fail_closed():
    r=review([tick(1,99,99.1,1)],max_gap_seconds=2)
    assert not r["gap_threshold_met"]
    assert review([])["status"]=="no_quotes_in_window"
    with pytest.raises(ValueError): review([tick(2,99,99.1,2),tick(1,99,99.1,3)])
    with pytest.raises(ValueError): review([tick(1,99,99.1,1),replace(tick(2,99,99.1,2),source_id="other")])
    with pytest.raises(ValueError): review([tick(1,99,99.1,1)],stop_changes=[(BASE,101)])

def test_mt5_sparse_export_requires_explicit_offset_and_flags(tmp_path):
    p=tmp_path/"ticks.csv"
    p.write_text("<DATE>\t<TIME>\t<BID>\t<ASK>\t<FLAGS>\n2026.01.01\t02:00:01.100\t99\t99.1\t6\n2026.01.01\t02:00:01.100\t98.9\t\t2\n")
    with pytest.raises(ValueError): list(read_export(p,symbol="FX",tick_offset=None))
    ticks=list(read_export(p,symbol="FX",tick_offset="+02:00"))
    assert ticks[0].timestamp==BASE+timedelta(seconds=1.1)
    assert ticks[1].ask==99.1
    assert ticks[0].source_file_sha256==ticks[1].source_file_sha256
    p.write_text(p.read_text().replace("\t2\n","\t6\n"))
    with pytest.raises(ValueError): list(read_export(p,symbol="FX",tick_offset="+02:00"))

def test_normalized_csv_reuses_canonical_parser(tmp_path):
    p=tmp_path/"quote.csv"
    p.write_text("timestamp,bid,ask\n2026-01-01T00:00:01Z,97.9,98.1\n")
    assert review(read_export(p,symbol="FX",tick_offset=None))["status"]=="bid_only_target_observed"


def test_actual_paper_execution_does_not_close_sell_when_only_bid_reaches_tp():
    e=ExecutionEngine(ReservationBook(S,L),"X","SIM",max_spread=.5)
    proposal=replace(P,side="sell",entry=100,stop=101)
    i=Intent("spread",proposal,"X","SIM","v1","fixture","limit",98,T,T+timedelta(seconds=5))
    assert e.submit(i,T)==()
    e.on_quote(Quote(T+timedelta(seconds=1),100,100.1),instrument="X",venue="SIM")
    e.on_quote(Quote(T+timedelta(seconds=2),97.9,98.1),instrument="X",venue="SIM")
    assert [x.state for x in e.events]==["pending","hypothetical_fill"]
    e.on_quote(Quote(T+timedelta(seconds=3),97.9,98),instrument="X",venue="SIM")
    assert e.events[-1].state=="target_exit"
