"""Read-only, bounded USD-M public MCP depth/tape receipt review.

Two sampled books are not a reconstructed order book, or proof of passive
queue additions, cancellations or absorption. All quantities are base units.
No network, keys, broker actions, current-price claims or decision authority.
"""
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from hashlib import sha256
import json
import os
from pathlib import Path
import re

from .footprint import binance_aggregate_prints, footprint
from .dataset_catalog import DatasetCatalog

PROVIDER = "binance_mcp_public_usds"
VENUE = "BINANCE_FUTURES_USDM"
BOOK = "binance_get_futures_usds_order_book"
TAPE = "binance_get_futures_usds_compressed_aggregate_trades_list"
TYPE = "USDM_DEPTH_TAPE_OBSERVATION"
MAX_BYTES = 2_000_000
EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _unique(pairs):
    out = {}
    for key, value in pairs:
        _require(key not in out, "duplicate JSON key")
        out[key] = value
    return out


def _loads(data):
    def bad(_):
        raise ValueError("nonfinite JSON")
    try:
        return json.loads(data, object_pairs_hook=_unique, parse_constant=bad)
    except (TypeError, UnicodeError, RecursionError, OverflowError) as exc:
        raise ValueError("invalid JSON") from exc


def _canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def _utc(s):
    _require(isinstance(s,str), "timestamp must be UTC string")
    try:
        t=datetime.fromisoformat(s)
    except (ValueError, OverflowError) as exc:
        raise ValueError("invalid UTC timestamp") from exc
    _require(t.utcoffset()==timedelta(0), "timestamp must be UTC")
    return t


def _int(v):
    _require(type(v) is int and 0<v<=2**53-1, "invalid provider integer")
    return v


def _time(ms):
    try: return EPOCH+timedelta(milliseconds=_int(ms))
    except OverflowError as exc: raise ValueError("invalid provider time") from exc


def _decimal(v, *, zero=False):
    _require(isinstance(v,str) and re.fullmatch(r"[0-9]{1,12}(?:\.[0-9]{1,12})?",v), "invalid provider decimal")
    x=Decimal(v)
    _require(x>=0 if zero else x>0,"invalid quantity or price")
    return x


def _book(data, n, started, received):
    _require(isinstance(data,dict) and set(data)=={"lastUpdateId","T","E","bids","asks"},"invalid depth schema")
    u=_int(data['lastUpdateId']);trans=_time(data['T']);event=_time(data['E'])
    _require(started-timedelta(seconds=2)<=trans<=event<=received and event-trans<=timedelta(seconds=2),"stale or future depth")
    sides=[]
    for name in ('bids','asks'):
        rows=data[name];_require(isinstance(rows,list) and len(rows)==n,"depth count differs from request")
        _require(all(isinstance(x,list) and len(x)==2 for x in rows), "invalid level")
        levels=[(_decimal(p),_decimal(q)) for p,q in rows]
        _require(all(a[0]>b[0] if name=='bids' else a[0]<b[0] for a,b in zip(levels,levels[1:])),"unsorted or duplicate depth levels")
        sides.append(levels)
    _require(sides[0][0][0]<sides[1][0][0],"crossed book")
    return dict(id=u,ms=data['T'],event_ms=data['E'],received=received,levels=sides,raw=data,n=n)


def _summary(book,n):
    bids,asks=book['levels'];bid,ask=bids[0][0],asks[0][0]
    b=sum(q for _,q in bids[:n]);a=sum(q for _,q in asks[:n]);mid=(bid+ask)/2
    return dict(last_update_id=book['id'],transaction_utc=_time(book['ms']).isoformat(),
                message_utc=_time(book['event_ms']).isoformat(),received_at=book['received'].isoformat(),requested_levels=book['n'],
                compared_levels=n,best_bid=str(bid),best_ask=str(ask),spread=str(ask-bid),spread_bps=str((ask-bid)/mid*10000),
                bid_total=str(b),ask_total=str(a),displayed_imbalance=str((b-a)/(b+a)))


def _trade(r, received):
    _require(isinstance(r,dict) and set(r) in ({'a','p','q','nq','f','l','T','m'},{'a','p','q','f','l','T','m'}),"invalid aggregate trade schema")
    _int(r['a']);f=_int(r['f']);l=_int(r['l']);t=_time(r['T'])
    _require(f<=l and t<=received and type(r['m']) is bool,"invalid trade sequence, clock or maker flag")
    _decimal(r['p']);q=_decimal(r['q'])
    if 'nq' in r: _require(_decimal(r['nq'],zero=True)<=q,"invalid normal quantity")


def review_capture(raw:bytes, *, bin_size:Decimal):
    """Validate local captured tool results, not a cryptographically attested feed.

    A saturated time-window page may be followed by one contiguous inclusive
    fromId page that crosses the end. Both endpoint milliseconds are excluded;
    receipt ordering is checked. Aggregate ID continuity is not WebSocket depth
    continuity and does not establish completeness beyond returned market trades.
    """
    _require(isinstance(raw,bytes) and 0<len(raw)<=MAX_BYTES,"oversized or missing capture")
    _require(isinstance(bin_size,Decimal) and bin_size.is_finite() and Decimal('0.000000000001')<=bin_size<=Decimal('1000000000000'),"invalid price bin")
    cap=_loads(raw)
    _require(isinstance(cap,dict) and set(cap)=={'provider','scope','records'} and cap['provider']==PROVIDER,"unsupported source")
    scope=cap['scope'];_require(isinstance(scope,dict),"invalid scope")
    symbol=scope.get('symbol');_require(isinstance(symbol,str) and re.fullmatch(r'[A-Z0-9]{2,20}USDT',symbol) and scope==dict(symbol=symbol,product='USD-M',venue=VENUE),"invalid product scope")
    rows=cap['records'];_require(isinstance(rows,list) and 3<=len(rows)<=5,"invalid capture count")
    books=[];pages=[];receipts=[];duplicates=0;prior_end=None
    for rec in rows:
        _require(isinstance(rec,dict) and set(rec)=={'tool','args','started_at','received_at','payload','structured','is_error'} and rec['is_error'] is False,"invalid or failed MCP receipt")
        started=_utc(rec['started_at']);received=_utc(rec['received_at'])
        _require(started<=received<=started+timedelta(seconds=15) and (prior_end is None or prior_end<=started),"receipt order or latency invalid")
        prior_end=received
        p=rec['payload'];_require(isinstance(p,str) and 0<len(p)<=MAX_BYTES,"invalid payload")
        data=_loads(p);_require(_canonical(data)==_canonical(rec['structured']),"payload/structured mismatch")
        args=rec['args'];_require(isinstance(args,dict) and args.get('symbol')==symbol,"receipt scope mismatch")
        receipts.append(dict(tool=rec['tool'],args=args,started_at=started.isoformat(),received_at=received.isoformat(),payload_sha256=sha256(p.encode()).hexdigest()))
        if rec['tool']==BOOK:
            _require(not pages and set(args)=={'symbol','limit'} and type(args['limit']) is int and args['limit'] in (5,10,20,50),"invalid depth request")
            b=_book(data,args['limit'],started,received)
            if books and b['id']==books[-1]['id']:
                _require(data==books[-1]['raw'],"conflicting repeated depth ID")
                duplicates+=1;continue
            _require(not books or (b['id']>books[-1]['id'] and b['ms']>books[-1]['ms'] and b['event_ms']>=books[-1]['event_ms']),"nonmonotonic depth observations")
            books.append(b)
        elif rec['tool']==TAPE:
            _require(len(books)==2 and len(pages)<2 and type(args.get('limit')) is int and args['limit']==1000,"invalid tape request")
            _require(started>=_time(books[1]['event_ms']),"tape queried before last depth")
            _require(isinstance(data,dict) and set(data)=={'result'} and isinstance(data['result'],list) and 0<len(data['result'])<=1000,"empty or malformed tape page")
            for row in data['result']: _trade(row,received)
            pages.append((args,data['result'],received))
        else: raise ValueError("unexpected source tool")
    _require(len(books)==2 and len(pages) in (1,2),"need two distinct depth observations and tape")
    start=books[0]['ms']+1;end=books[1]['ms']-1
    _require(0<end-start<=60000,"invalid depth bracket span")
    a,first,first_at=pages[0]
    _require(a==dict(symbol=symbol,limit=1000,startTime=start,endTime=end) and type(a['startTime']) is int and type(a['endTime']) is int,"first page must bind exact closed interior window")
    _require(all(start<=r['T']<=end for r in first),"trade outside requested time window")
    combined=list(first);received_times=[first_at]*len(first);outside=0
    if len(first)==1000:
        _require(len(pages)==2,"saturated tape without boundary evidence")
        a,second,at=pages[1]
        _require(a==dict(symbol=symbol,limit=1000,fromId=first[-1]['a']+1) and type(a['fromId']) is int,"invalid continuation request")
        _require(second[-1]['T']>end,"continuation does not cross end boundary")
        combined.extend(second);received_times.extend([at]*len(second))
    else:_require(len(pages)==1,"unexpected continuation")
    for a,b in zip(combined,combined[1:]):
        _require(b['a']==a['a']+1 and b['T']>=a['T'] and b['f']>a['l'],"noncontiguous aggregate ID, unordered time or overlapping raw IDs")
    # Raw ID jumps may denote non-market records. Do not infer that observed
    # market trade flow is missing or complete from a raw ID jump alone.
    eligible=[(r,at) for r,at in zip(combined,received_times) if start<=r['T']<=end]
    outside=len(combined)-len(eligible)
    _require(bool(eligible),"no tape inside depth bracket")
    raw_gaps=sum(b[0]['f']!=a[0]['l']+1 for a,b in zip(eligible,eligible[1:]))
    prints=[binance_aggregate_prints([r],instrument=symbol,received_at=at)[0] for r,at in eligible]
    # The positive window-complete flag in footprint is explicitly provider
    # reported, not independent verification. Be conservative on raw ID jumps.
    fp=footprint(prints,start=_time(start),end=_time(end+1),as_of=prior_end,bin_size=bin_size,window_complete=raw_gaps==0)
    normal=None
    if all('nq' in r for r,_ in eligible):
        buy=sum((_decimal(r['nq'],zero=True) for r,_ in eligible if not r['m']),Decimal(0));sell=sum((_decimal(r['nq'],zero=True) for r,_ in eligible if r['m']),Decimal(0));q=Decimal(fp['total_volume']);normal=dict(buy=str(buy),sell=str(sell),delta=str(buy-sell),total=str(buy+sell),rpi_inclusive_minus_normal=str(q-buy-sell))
    n=min(b['n'] for b in books)
    return dict(schema='usdm_sampled_depth_tape_v1',status='observed_depth_and_tape',instrument=symbol,venue=VENUE,source_sha256=sha256(raw).hexdigest(),
                available_at=prior_end.isoformat(),comparable_depth_levels=n,books=[_summary(b,n) for b in books],duplicate_book_receipts=duplicates,
                interval_ms=books[1]['ms']-books[0]['ms'],tape_pages=len(pages),tape_rows_outside_window=outside,raw_trade_id_gaps=raw_gaps,
                first_aggregate_id=eligible[0][0]['a'],last_aggregate_id=eligible[-1][0]['a'],provider_span_closed=True,
                independent_coverage_verified=False,depth_sequence_verified=False,passive_replenishment_verified=False,
                normal_quantity=normal,footprint=fp,receipts=receipts,execution_authorized=False,
                limitation='Two sampled non-RPI books; aggregate tape may include RPI and excludes some trade types. No reconstructed depth, order queue, passive absorption, execution or predictive claim.')


def archive_capture(raw,root,catalog,*,bin_size):
    report=review_capture(raw,bin_size=bin_size);digest=report['source_sha256'];at=_utc(report['available_at'])
    _require(at<=datetime.now(timezone.utc),"future-declared receipt")
    folder=Path(root)/'depth_tape_archive';folder.mkdir(parents=True,exist_ok=True);_require(not folder.is_symlink(),"unsafe archive")
    path=folder/(digest+'.json')
    try:
        with path.open('xb') as f:f.write(raw);f.flush();os.fsync(f.fileno())
    except FileExistsError:
        _require(not path.is_symlink() and path.is_file() and path.stat().st_size==len(raw) and path.read_bytes()==raw,"conflicting immutable capture")
    meta=dict(receipt_type=report['schema'],review_sha256=sha256(_canonical(report)).hexdigest(),bin_size=str(bin_size),depth_sequence_verified=False,independent_coverage_verified=False)
    existing=[r for r in catalog.list_datasets() if r['dataset_type']==TYPE and r['source_id']==PROVIDER and r['source_sha256']==digest]
    count=len(report['receipts'])
    if existing:
        _require(len(existing)==1 and existing[0]['status']=='complete',"catalog requires reconciliation")
        row=existing[0];manifest_path=catalog.manifest_dir/(row['dataset_serial']+'.json')
        _require(Path(row['manifest_path'])==manifest_path and not manifest_path.is_symlink() and manifest_path.is_file() and manifest_path.stat().st_size<=MAX_BYTES,"invalid manifest")
        raw_manifest=manifest_path.read_bytes();m=_loads(raw_manifest)
        payload=dict(dataset_serial=row['dataset_serial'],dataset_id=row['dataset_id'],status='complete',row_count=count,coverage_start_utc=report['receipts'][0]['received_at'],coverage_end_utc=at.isoformat(),missing_interval_count=0,source_sha256=digest,manifest_path=str(manifest_path),parquet_path=None,manifest_sha256=sha256(raw_manifest).hexdigest(),parquet_files=[])
        _require(m['metadata']==meta and m['row_count']==count and sha256(_canonical(payload)).hexdigest()==row['receipt_sha256'],"conflicting catalog manifest")
        receipt=row['receipt_sha256']
    else:
        ident=catalog.reserve(dataset_type=TYPE,instrument=report['instrument'],source_id=PROVIDER,source_sha256=digest,now=at)
        receipt=catalog.commit_ingestion(ident,rows=report['receipts'],timestamps=[_utc(r['received_at']) for r in report['receipts']],write_parquet=False,metadata=meta).receipt_sha256
    return dict(report,catalog_receipt_sha256=receipt)


def main(argv=None):
    import argparse
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--capture',type=Path,required=True);p.add_argument('--state-dir',type=Path,required=True);p.add_argument('--bin-size',type=Decimal,default=Decimal('1'));a=p.parse_args(argv)
    _require(not a.capture.is_symlink() and a.capture.is_file() and a.capture.stat().st_size<=MAX_BYTES,'capture file unavailable or oversized')
    with DatasetCatalog(a.state_dir/'catalog.sqlite3',a.state_dir/'manifests') as cat: result=archive_capture(a.capture.read_bytes(),a.state_dir,cat,bin_size=a.bin_size)
    print(json.dumps(result,allow_nan=False,sort_keys=True));return 0

if __name__=='__main__': raise SystemExit(main())
