"""Read-only CFTC listed-futures positioning context.

Receipt time is the time our importer observed a complete response, never
the report date or nominal publication time. Local hashes are integrity
evidence, not authentication; no broker/order or calendar-clearance API.
"""
from datetime import date, datetime, timedelta, timezone
from hashlib import sha256
import json
import sqlite3
import os
from pathlib import Path
import re
import tempfile
from urllib.parse import urlencode
from urllib.request import Request, build_opener, HTTPRedirectHandler
from zoneinfo import ZoneInfo

HOST="https://publicreporting.cftc.gov"
FINANCIAL="gpe5-46if"
COMMODITY="72hh-3qpy"
PROVIDER="cftc_futures_only"
SCHEMA="cftc-positioning-observed-v1"
MAX_ROWS=104
MAX_BYTES=256*1024
MAX_AGE=timedelta(days=10)
FIELDS={
    FINANCIAL:{"leveraged_money":("lev_money_positions_long","lev_money_positions_short"),
               "asset_manager":("asset_mgr_positions_long","asset_mgr_positions_short")},
    COMMODITY:{"managed_money":("m_money_positions_long_all","m_money_positions_short_all")},
}
# These are exact reviewed exchange futures codes, not broker CFD mappings.
# Negative orientation for a USD-base pair versus its USD-quoted future.
CONTRACTS={
    "EURUSD":(FINANCIAL,"099741",1),"GBPUSD":(FINANCIAL,"096742",1),
    "USDJPY":(FINANCIAL,"097741",-1),"USDCAD":(FINANCIAL,"090741",-1),
    "USDCHF":(FINANCIAL,"092741",-1),"AUDUSD":(FINANCIAL,"232741",1),
    "NZDUSD":(FINANCIAL,"112741",1),"XAUUSD":(COMMODITY,"088691",1),
    "USOIL":(COMMODITY,"067651",1),"NAS100":(FINANCIAL,"209742",1),
    "BTCUSDT":(FINANCIAL,"133741",1),
}
# Explicit reviewed short schedule, not a formula for holidays/history.
# CFTC Release 9336-26 and public schedule dated 2026-12-31.
# Unmapped observations retain unknown publication schedule and are never
# made historically available by an inferred schedule.
SCHEDULE={"2026-12-01":"2026-12-04","2026-12-08":"2026-12-11",
          "2026-12-14":"2026-12-16","2026-12-16":"2026-12-18",
          "2026-12-21":"2026-12-23","2026-12-28":"2026-12-30"}
# Only explicitly listed ordinary Wednesday/Friday releases. Monday
# holiday-delay dates remain unmapped because the table does not state
# their observation dates. This is a dated tentative schedule, not
# evidence of publication, and must be refreshed after 2027.
_PUBLISHED_2027={
    1:(6,8,13,15,20,22,27,29),2:(3,5,10,12,17,19,24,26),
    3:(3,5,10,12,17,19,24,26,31),4:(2,7,9,14,16,21,23,28,30),
    5:(5,7,12,14,19,21,26,28),6:(2,4,9,11,16,23,25,30),
    7:(2,7,9,14,16,21,23,28,30),8:(4,6,11,13,18,20,25,27),
    9:(1,3,8,10,15,17,22,24,29),10:(1,6,8,13,15,20,22,27,29),
    11:(3,5,10,17,19,24),12:(1,3,8,10,15,17,22,29),
}
for _month,_days in _PUBLISHED_2027.items():
    for _day in _days:
        _release=date(2027,_month,_day)
        if _release.weekday() not in (2,4):
            raise ValueError("invalid reviewed CFTC publication calendar")
        SCHEDULE[(_release-timedelta(days=2)).isoformat()]=_release.isoformat()

SCHEDULE_SOURCE="https://www.cftc.gov/MarketReports/CommitmentsofTraders/ReleaseSchedule/index.htm?page=1"


def _canonical(obj):
    return json.dumps(obj,sort_keys=True,separators=(",",":"),allow_nan=False).encode()


def _utc(t):
    if not isinstance(t,datetime) or t.utcoffset()!=timedelta(0):
        raise ValueError("explicit UTC time required")
    return t


def _date(s):
    if type(s) is not str or re.fullmatch(r"\d{4}-\d{2}-\d{2}",s) is None:
        raise ValueError("invalid report date")
    return date.fromisoformat(s)


def scheduled_release(report_date):
    """Return a reviewed tentative schedule, never actual publication time."""
    _date(report_date)
    if report_date not in SCHEDULE:return None
    local=datetime.fromisoformat(SCHEDULE[report_date]+"T15:30").replace(tzinfo=ZoneInfo("America/New_York"))
    return local.astimezone(timezone.utc)


def _contract(instrument):
    if type(instrument) is not str or instrument not in CONTRACTS:
        raise ValueError("unreviewed CFTC contract mapping")
    return CONTRACTS[instrument]


def _integer(x):
    if type(x) is str and re.fullmatch(r"[0-9]{1,12}",x):
        x=int(x)
    if type(x) is not int or not 0<=x<=10**12:
        raise ValueError("invalid position count")
    return x


def _normalize(raw,dataset,code,received,limit):
    if type(raw) is not bytes or not 0<len(raw)<=MAX_BYTES:
        raise ValueError("invalid CFTC response size")
    def unique_object(items):
        obj={}
        for key,value in items:
            if key in obj:raise ValueError("duplicate JSON field")
            obj[key]=value
        return obj
    data=json.loads(raw,object_pairs_hook=unique_object)
    if type(data) is not list or not 1<=len(data)<=limit:
        raise ValueError("empty or oversized CFTC data")
    rows={}
    for item in data:
        if type(item) is not dict or item.get("cftc_contract_market_code")!=code:
            raise ValueError("wrong CFTC contract")
        stamp=item.get("report_date_as_yyyy_mm_dd")
        if type(stamp) is not str or re.fullmatch(r"\d{4}-\d{2}-\d{2}T00:00:00(?:\.0{1,6})?",stamp) is None:
            raise ValueError("date field not a report date")
        day=stamp[:10]
        # Date is an as-of day in Eastern time, not a time of publication.
        if _date(day)>=received.astimezone(ZoneInfo("America/New_York")).date():
            raise ValueError("report not yet observable")
        scheduled=scheduled_release(day)
        if scheduled is not None and received<scheduled:
            raise ValueError("receipt predates reviewed publication schedule")
        oi=_integer(item.get("open_interest_all"))
        if not oi:raise ValueError("nonpositive open interest")
        categories={}
        for cat,(lk,sk) in FIELDS[dataset].items():
            long,short=_integer(item.get(lk)),_integer(item.get(sk))
            if max(long,short)>oi:raise ValueError("positions exceed open interest")
            categories[cat]={"long":long,"short":short}
        row=dict(report_date=day,open_interest=oi,categories=categories,
                 scheduled_release_at=scheduled.isoformat() if scheduled else None)
        if day in rows and rows[day]!=row:raise ValueError("conflicting CFTC report rows")
        rows[day]=row
    return sorted(rows.values(),key=lambda r:r["report_date"],reverse=True)


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None


def _fetch(path):
    # Only paths generated internally from the reviewed mapping and fixed
    # select list. HTTPS verified by stdlib; redirects deliberately rejected.
    with build_opener(_NoRedirect()).open(
            Request(HOST+path,headers={"Accept":"application/json"}),timeout=15) as response:
        if response.status!=200:raise RuntimeError("CFTC read unavailable")
        data=response.read(MAX_BYTES+1)
    if len(data)>MAX_BYTES:raise ValueError("CFTC response too large")
    return data


def fetch_positioning(instrument,*,limit=53,fetch=None,clock=None):
    """Capture one bounded public futures-only read, no API key or paid call.

    The injectable transport/clock are fixture seams, not source attestation.
    The production default records UTC only after the complete response.
    """
    dataset,code,_=_contract(instrument)
    if type(limit) is not int or not 1<=limit<=MAX_ROWS:raise ValueError("invalid query limit")
    fields=["cftc_contract_market_code","report_date_as_yyyy_mm_dd","open_interest_all"]
    for pair in FIELDS[dataset].values():fields.extend(pair)
    path="/resource/"+dataset+".json?"+urlencode({
        "$select":",".join(fields),"$where":"cftc_contract_market_code='"+code+"'",
        "$order":"report_date_as_yyyy_mm_dd DESC","$limit":str(limit)})
    raw=(_fetch if fetch is None else fetch)(path)
    received=_utc(datetime.now(timezone.utc) if clock is None else clock())
    _normalize(raw,dataset,code,received,limit)
    snapshot=dict(schema=SCHEMA,provider=PROVIDER,instrument=instrument,dataset=dataset,
                  contract_code=code,received_at=received.isoformat(),requested_limit=limit,
                  raw_sha256=sha256(raw).hexdigest(),raw_json=raw.decode("utf-8"))
    return dict(snapshot,receipt_sha256=sha256(_canonical(snapshot)).hexdigest())


def _validate(snapshot,instrument):
    dataset,code,orientation=_contract(instrument)
    keys={"schema","provider","instrument","dataset","contract_code","received_at",
          "requested_limit","raw_sha256","raw_json","receipt_sha256"}
    if (type(snapshot) is not dict or set(snapshot)!=keys or
            (snapshot["schema"],snapshot["provider"],snapshot["instrument"],snapshot["dataset"],snapshot["contract_code"])!=
            (SCHEMA,PROVIDER,instrument,dataset,code)):
        raise ValueError("CFTC snapshot scope mismatch")
    limit=snapshot["requested_limit"]
    if type(limit) is not int or not 1<=limit<=MAX_ROWS:raise ValueError("invalid query limit")
    if type(snapshot["raw_json"]) is not str or len(snapshot["raw_json"])>MAX_BYTES:
        raise ValueError("invalid raw response")
    raw=snapshot["raw_json"].encode("utf-8")
    if (sha256(raw).hexdigest()!=snapshot["raw_sha256"] or
            sha256(_canonical({k:v for k,v in snapshot.items() if k!="receipt_sha256"})).hexdigest()!=snapshot["receipt_sha256"]):
        raise ValueError("CFTC receipt integrity mismatch")
    received=_utc(datetime.fromisoformat(snapshot["received_at"]))
    return received,_normalize(raw,dataset,code,received,limit),orientation


def positioning_context(snapshot,*,as_of,instrument):
    """As-received lagged futures crowding, not a directional trading signal."""
    result=dict(status="positioning_unavailable",instrument=instrument,execution_authorized=False,
                advisory_only=True,spot_order_flow=False,calendar_clearance=False)
    try:
        as_of=_utc(as_of)
        received,rows,sign=_validate(snapshot,instrument)
        if received>as_of:return result
        latest=rows[0]
        if (as_of.astimezone(ZoneInfo("America/New_York")).date()-_date(latest["report_date"]))>MAX_AGE:
            return dict(result,status="positioning_stale")
        cats={}
        for cat,counts in latest["categories"].items():
            net=sign*(counts["long"]-counts["short"])
            share=net/latest["open_interest"]
            past=[sign*(r["categories"][cat]["long"]-r["categories"][cat]["short"])/r["open_interest"] for r in rows[1:]]
            # Comparison uses only earlier report dates available in this
            # retrieval. Historical revisions and actual publication times
            # are unknown; never pass this off as a historical OOS feature.
            percentile=None if len(past)<20 else (sum(x<share for x in past)+.5*sum(x==share for x in past))/len(past)
            cats[cat]=dict(futures_long=counts["long"],futures_short=counts["short"],oriented_net=net,
                           net_share=share,retrospective_percentile=percentile,prior_report_count=len(past))
        return dict(result,status="advisory_positioning",provider=PROVIDER,dataset=snapshot["dataset"],
                    contract_code=snapshot["contract_code"],report_date=latest["report_date"],
                    scheduled_release_at=latest["scheduled_release_at"],actual_publication_at=None,
                    available_at=received.isoformat(),open_interest=latest["open_interest"],
                    orientation=sign,categories=cats,row_count=len(rows),retrospective_history_only=True,
                    evidence_type="local_retrieval_unattested",receipt_sha256=snapshot["receipt_sha256"],
                    raw_sha256=snapshot["raw_sha256"],listed_futures_proxy=True)
    except (ValueError,TypeError,KeyError,AttributeError,OverflowError,RecursionError):
        return result


def persist_positioning(snapshot,catalog,*,write_parquet=True,output_root="data/parquet"):
    """Use the canonical catalogue; coverage timestamps are receipt times."""
    instrument=snapshot["instrument"]
    received,rows,sign=_validate(snapshot,instrument)
    ident=catalog.reserve(dataset_type="CFTC_FUTURES_POSITIONING",instrument=instrument,
                          source_id=PROVIDER+":"+snapshot["dataset"]+":"+snapshot["contract_code"],
                          source_sha256=snapshot["raw_sha256"],now=received)
    flattened=[]
    for row in rows:
        item={k:v for k,v in row.items() if k!="categories"}
        for cat,c in row["categories"].items():
            item[cat+"_long"]=c["long"];item[cat+"_short"]=c["short"]
        item["available_at"]=received.isoformat();flattened.append(item)
    receipt=catalog.commit_ingestion(ident,rows=flattened,timestamps=[received]*len(rows),
        output_root=output_root,write_parquet=write_parquet,metadata=dict(
        timestamp_semantics="observed_retrieval_utc",report_dates=[r["report_date"] for r in rows],
        actual_publication_time_verified=False,receipt_sha256=snapshot["receipt_sha256"],
        orientation=sign,dataset=snapshot["dataset"],contract_code=snapshot["contract_code"],
        source_schedule=SCHEDULE_SOURCE))
    return ident,receipt


def snapshot_filename(instrument):
    _contract(instrument)
    return "cot_positioning_"+instrument+".json"


def write_positioning_snapshot(snapshot,root):
    """Retain immutable raw evidence and atomically refresh the local view."""
    instrument=snapshot["instrument"];_validate(snapshot,instrument)
    root=Path(root);root.mkdir(parents=True,exist_ok=True)
    archive=root/"cot_archive";archive.mkdir(exist_ok=True)
    if archive.is_symlink():raise ValueError("unsafe archive directory")
    raw=_canonical(snapshot)
    if len(raw)>2*MAX_BYTES:raise ValueError("snapshot exceeds local size limit")
    saved=archive/(snapshot["receipt_sha256"]+".json")
    try:
        with saved.open("xb") as f:f.write(raw)
    except FileExistsError:
        if saved.is_symlink() or saved.stat().st_size>2*MAX_BYTES or saved.read_bytes()!=raw:raise ValueError("conflicting immutable receipt")
    latest=root/snapshot_filename(instrument)
    if latest.exists():
        if latest.is_symlink() or latest.stat().st_size>2*MAX_BYTES:raise ValueError("unsafe prior snapshot")
        old=json.loads(latest.read_bytes());prior,_,_=_validate(old,instrument)
        current,_,_=_validate(snapshot,instrument)
        if prior>current or (prior==current and old!=snapshot):raise ValueError("stale or conflicting snapshot")
    with tempfile.NamedTemporaryFile(dir=root,prefix=".cot-",delete=False) as f:
        tmp=Path(f.name);f.write(raw);f.flush();os.fsync(f.fileno())
    try:os.replace(tmp,latest)
    finally:tmp.unlink(missing_ok=True)
    return latest


def load_positioning_snapshot(root,instrument):
    path=Path(root)/snapshot_filename(instrument)
    try:
        if path.is_symlink() or not path.is_file() or path.stat().st_size>2*MAX_BYTES:return None
        data=json.loads(path.read_bytes());_validate(data,instrument)
        return data
    except (ValueError,OSError,TypeError,KeyError,AttributeError,RecursionError):return None


def main(argv=None):
    """Explicit read-only collection; no background worker or broker access."""
    import argparse
    from .dataset_catalog import DatasetCatalog
    parser=argparse.ArgumentParser(description="Capture bounded CFTC futures-only positioning evidence.")
    parser.add_argument("--state-dir",type=Path,required=True)
    parser.add_argument("--symbols",nargs="+",choices=sorted(CONTRACTS),required=True)
    parser.add_argument("--limit",type=int,default=53,choices=range(1,MAX_ROWS+1))
    parser.add_argument("--metadata-only",action="store_true",help="Archive raw receipts and catalog metadata without optional Parquet")
    args=parser.parse_args(argv)
    if len(set(args.symbols))!=len(args.symbols):parser.error("duplicate symbols")
    results=[]
    with DatasetCatalog(args.state_dir/"catalog"/"datasets.sqlite3",args.state_dir/"manifests") as catalog:
        for symbol in args.symbols:
            try:
                snapshot=fetch_positioning(symbol,limit=args.limit)
                _,receipt=persist_positioning(snapshot,catalog,write_parquet=not args.metadata_only,
                                               output_root=args.state_dir/"parquet")
                write_positioning_snapshot(snapshot,args.state_dir)
                result=positioning_context(snapshot,as_of=datetime.now(timezone.utc),instrument=symbol)
                results.append(dict(result,ingestion_receipt=receipt.receipt_sha256))
            except (ValueError,OSError,RuntimeError,TypeError,KeyError,RecursionError,sqlite3.Error) as exc:
                results.append(dict(instrument=symbol,status="positioning_capture_failed",
                                    error_type=type(exc).__name__,execution_authorized=False))
    print(json.dumps(dict(results=results,execution_authorized=False),indent=2,allow_nan=False))
    return 0 if all(r["status"]=="advisory_positioning" for r in results) else 1


if __name__=="__main__":
    raise SystemExit(main())
