from datetime import datetime,timedelta,timezone
import json
import pytest
from ict_smc_quant.cftc_positioning import (
    CONTRACTS, fetch_positioning, positioning_context, persist_positioning,
    scheduled_release, snapshot_filename, write_positioning_snapshot,
)
from ict_smc_quant.market_context import daily_trading_plan
from ict_smc_quant.dataset_catalog import DatasetCatalog

T=datetime(2026,12,31,4,tzinfo=timezone.utc)

def row(code="099741", day="2026-12-28", long="30",short="10",oi="100"):
    return dict(cftc_contract_market_code=code,report_date_as_yyyy_mm_dd=day+"T00:00:00.000",
                open_interest_all=oi,lev_money_positions_long=long,lev_money_positions_short=short,
                asset_mgr_positions_long="9",asset_mgr_positions_short="29")

def snap(symbol="EURUSD", rows=None, received=T):
    if rows is None:rows=[row(CONTRACTS[symbol][1])]
    return fetch_positioning(symbol,fetch=lambda path:json.dumps(rows).encode(),clock=lambda:received)

def test_actual_receipt_not_report_date_and_release_schedule():
    s=snap()
    assert scheduled_release("2026-12-28")==datetime(2026,12,30,20,30,tzinfo=timezone.utc)
    assert scheduled_release("2026-12-23") is None # holiday exception not inferred
    assert positioning_context(s,as_of=T-timedelta(seconds=1),instrument="EURUSD")["status"]=="positioning_unavailable"
    c=positioning_context(s,as_of=T,instrument="EURUSD")
    assert c["status"]=="advisory_positioning"
    assert c["available_at"]==T.isoformat() and c["actual_publication_at"] is None
    assert c["categories"]["leveraged_money"]["net_share"]==pytest.approx(.2)
    assert c["categories"]["asset_manager"]["net_share"]==pytest.approx(-.2)
    assert not c["execution_authorized"] and not c["spot_order_flow"]
    with pytest.raises(ValueError):
        snap(received=datetime(2026,12,30,20,29,tzinfo=timezone.utc))

@pytest.mark.parametrize("symbol,expected",[("EURUSD",.2),("USDJPY",-.2),("USDCHF",-.2),("USDCAD",-.2)])
def test_currency_orientation(symbol,expected):
    c=positioning_context(snap(symbol),as_of=T,instrument=symbol)
    assert c["categories"]["leveraged_money"]["net_share"]==pytest.approx(expected)

@pytest.mark.parametrize("rows",[
    [row("20974+")], [row(oi="0")], [row(long="101")], [row(long="-1")],
    [row(day="2027-01-01")], [row(),row(long="31")], [row(long="NaN")],
    [dict(row(),report_date_as_yyyy_mm_dd="2026-12-28T21:00:00")],
])
def test_invalid_rows_fail_closed(rows):
    with pytest.raises(ValueError):snap(rows=rows)

def test_duplicates_and_cross_report_scope():
    s=snap(rows=[row(),row()])
    assert positioning_context(s,as_of=T,instrument="EURUSD")["row_count"]==1
    assert positioning_context(s,as_of=T,instrument="GBPUSD")["status"]=="positioning_unavailable"
    with pytest.raises(ValueError):snap("DXY",rows=[])
    with pytest.raises(ValueError):snap("NAS100",rows=[row("20974+")])
    s["raw_json"]=s["raw_json"].replace("30","31")
    assert positioning_context(s,as_of=T,instrument="EURUSD")["status"]=="positioning_unavailable"

def test_history_is_as_retrieved_not_point_in_time_backfill():
    from datetime import date
    rows=[row(day=(date(2026,12,28)-timedelta(days=7*i)).isoformat(),long=str(30-i)) for i in range(22)]
    c=positioning_context(snap(rows=rows),as_of=T,instrument="EURUSD")
    assert c["categories"]["leveraged_money"]["retrospective_percentile"]==1
    assert c["retrospective_history_only"] is True and c["actual_publication_at"] is None
    assert positioning_context(snap(rows=rows),as_of=T+timedelta(days=11),instrument="EURUSD")["status"]=="positioning_stale"

def test_commodity_fields_are_not_financial_categories():
    r=dict(cftc_contract_market_code="088691",report_date_as_yyyy_mm_dd="2026-12-28T00:00:00.000",
           open_interest_all="100",m_money_positions_long_all="30",m_money_positions_short_all="10")
    c=positioning_context(snap("XAUUSD",[r]),as_of=T,instrument="XAUUSD")
    assert set(c["categories"])=={"managed_money"} and c["categories"]["managed_money"]["net_share"]==pytest.approx(.2)

def test_fixed_query_and_actual_receipt_clock():
    from urllib.parse import parse_qs,urlsplit
    calls=[]
    def f(path):
        calls.append(path);return json.dumps([row()]).encode()
    s=fetch_positioning("EURUSD",fetch=f,clock=lambda:T,limit=53)
    q=parse_qs(urlsplit(calls[0]).query)
    assert urlsplit(calls[0]).path=="/resource/gpe5-46if.json"
    assert q["$where"]==["cftc_contract_market_code='099741'"] and q["$limit"]==["53"]
    assert s["received_at"]==T.isoformat()

def test_catalog_and_daily_plan_are_connected_without_trade_authority(tmp_path,monkeypatch):
    s=snap()
    with DatasetCatalog(tmp_path/"catalog.sqlite",tmp_path/"manifests") as cat:
        identity,receipt=persist_positioning(s,cat,write_parquet=False)
        manifest=json.loads(open(receipt.manifest_path,encoding="utf8").read())
        assert manifest["coverage"]["start_utc"]==T.isoformat()
        assert manifest["metadata"]["timestamp_semantics"]=="observed_retrieval_utc"
        assert identity.source_sha256==s["raw_sha256"]
    latest=write_positioning_snapshot(s,tmp_path)
    assert latest.name==snapshot_filename("EURUSD")
    assert latest.is_file() and len(list((tmp_path/"cot_archive").glob("*.json")))==1
    plan=daily_trading_plan(T,positioning_snapshots={"EURUSD":s})
    eur=next(x for x in plan["watchlist"] if x["symbol"]=="EURUSD")
    assert eur["positioning_context"]["status"]=="advisory_positioning"
    assert eur["state"]=="abstain" and not plan["execution_authorized"]
    monkeypatch.setenv("ICT_SMC_DATA_DIR",str(tmp_path))
    from ict_smc_quant.market_context import daily_plan_from_local_receipt
    # fixture receipt is dated 2026-12-31, so inject only the plan's read clock
    from ict_smc_quant import market_context
    original=market_context.daily_trading_plan
    monkeypatch.setattr(market_context,"daily_trading_plan",lambda as_of,*args,**kw:original(T,*args,**kw))
    eur=next(x for x in daily_plan_from_local_receipt()["watchlist"] if x["symbol"]=="EURUSD")
    assert eur["positioning_context"]["status"]=="advisory_positioning"


def test_runtime_context_is_advisory_and_bound_to_receipt():
    from dataclasses import replace
    from test_unified_runtime import runtime,candles,cycle,terms,estimate
    from ict_smc_quant.unified_runtime import UnifiedRuntime
    bars=[replace(b,instrument="EURUSD") for b in candles(at=T)]
    def run(s):
        rt=UnifiedRuntime(runtime(at=T).book,"EURUSD","SIM",quote_currency="USD",account_currency="USD",
                          max_spread=.2,round_trip_cost=1)
        def forecaster(b,t):
            return [replace(estimate(terms("buy"),t),instrument="EURUSD",trained_through=T-timedelta(minutes=15))]
        return cycle(rt,bars=bars,at=T,forecast=forecaster,positioning_snapshot=s)
    baseline,review=run(None),run(snap())
    assert baseline["status"]==review["status"]=="paper_pending"
    assert review["positioning_context"]["status"]=="advisory_positioning"
    assert baseline["paper_decision_receipt"]["context_evidence_sha256"]!=review["paper_decision_receipt"]["context_evidence_sha256"]
    assert not review["execution_authorized"]
    future=run(snap(received=T+timedelta(seconds=1)))
    assert future["positioning_context"]["status"]=="positioning_unavailable"


def test_local_snapshot_is_immutable_and_refuses_rollback(tmp_path):
    s=snap();write_positioning_snapshot(s,tmp_path);write_positioning_snapshot(s,tmp_path)
    assert len(list((tmp_path/"cot_archive").glob("*.json")))==1
    with pytest.raises(ValueError):write_positioning_snapshot(snap(received=T-timedelta(seconds=1)),tmp_path)


def test_capture_rejects_overlong_payload_and_duplicate_json_keys():
    with pytest.raises(ValueError):fetch_positioning("EURUSD",fetch=lambda p:b" "*300000,clock=lambda:T)
    raw=json.dumps([row()]).replace('"open_interest_all": "100"','"open_interest_all": "100", "open_interest_all": "99"')
    with pytest.raises(ValueError):fetch_positioning("EURUSD",fetch=lambda p:raw.encode(),clock=lambda:T)


def test_reviewed_schedule_handles_dst_and_does_not_infer_holiday():
    assert scheduled_release("2026-12-01")==datetime(2026,12,4,20,30,tzinfo=timezone.utc)
    assert scheduled_release("2027-03-15")==datetime(2027,3,17,19,30,tzinfo=timezone.utc)
    assert scheduled_release("2027-06-16") is None  # June 21 delayed, not inferred
    assert scheduled_release("2028-01-03") is None  # unreviewed future calendar
