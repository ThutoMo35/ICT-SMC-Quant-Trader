from datetime import datetime, timezone
from decimal import Decimal
import copy, json
import pytest

from ict_smc_quant.usdm_depth_tape import review_capture, archive_capture
from ict_smc_quant.dataset_catalog import DatasetCatalog

BASE=1798732780000

def utc(ms): return datetime.fromtimestamp(ms/1000,timezone.utc).isoformat()

def record(tool,args,begin,end,obj):
    return dict(tool=tool,args=args,started_at=utc(BASE+begin),received_at=utc(BASE+end),payload=json.dumps(obj),structured=obj,is_error=False)

def book(n,t,shift=0):
    return dict(lastUpdateId=n,E=BASE+t+2,T=BASE+t,
                bids=[[str(100+shift-i),str(i+1)] for i in range(5)],
                asks=[[str(101+shift+i),str(i+2)] for i in range(5)])

def trade(a,t,price='100',q='2',nq='1',m=False):
    return dict(a=a,f=2*a,l=2*a+1,T=BASE+t,p=price,q=q,nq=nq,m=m)

def fixture():
    args=dict(symbol='BTCUSDT',limit=5)
    return dict(provider='binance_mcp_public_usds',scope=dict(symbol='BTCUSDT',product='USD-M',venue='BINANCE_FUTURES_USDM'),records=[
        record('binance_get_futures_usds_order_book',args,0,20,book(7,10)),
        record('binance_get_futures_usds_order_book',args,1500,1520,book(9,1510,1)),
        record('binance_get_futures_usds_compressed_aggregate_trades_list',dict(symbol='BTCUSDT',limit=1000,startTime=BASE+11,endTime=BASE+1509),1600,1700,{'result':[trade(1,100),trade(2,200,q='3',nq='2',m=True)]})])

def evaluate(c): return review_capture(json.dumps(c).encode(),bin_size=Decimal('1'))

def edit(c,i,fn):
    x=c['records'][i];fn(x['structured']);x['payload']=json.dumps(x['structured'])

def test_scope_depth_and_rpi_are_separate():
    r=evaluate(fixture());assert r['status']=='observed_depth_and_tape';assert r['execution_authorized'] is False
    assert r['passive_replenishment_verified'] is False and r['depth_sequence_verified'] is False
    assert r['comparable_depth_levels']==5 and r['books'][0]['bid_total']=='15' and r['books'][0]['ask_total']=='20'
    assert r['footprint']['delta']=='-1' and r['normal_quantity']['total']=='3' and r['normal_quantity']['rpi_inclusive_minus_normal']=='2'
    assert r['provider_span_closed'] and not r['independent_coverage_verified']

@pytest.mark.parametrize('kind',['crossed','unsorted','negative','boolid','stale','future','nonmonotonic','duplicate-conflict','wrong-scope','wrong-window','missing-maker','bad-normal','id-gap','raw-overlap','tape-future','payload-mismatch','error','saturated-no-page'])
def test_rejects_invalid_observation(kind):
    c=fixture()
    if kind=='crossed':edit(c,0,lambda x:x['asks'][0].__setitem__(0,'99'))
    if kind=='unsorted':edit(c,0,lambda x:x['bids'].reverse())
    if kind=='negative':edit(c,0,lambda x:x['asks'][0].__setitem__(1,'-1'))
    if kind=='boolid':edit(c,0,lambda x:x.update(lastUpdateId=True))
    if kind=='stale':edit(c,0,lambda x:x.update(T=BASE-10000,E=BASE-9990))
    if kind=='future':edit(c,0,lambda x:x.update(E=BASE+25))
    if kind=='nonmonotonic':edit(c,1,lambda x:x.update(lastUpdateId=6))
    if kind=='duplicate-conflict':edit(c,1,lambda x:x.update(lastUpdateId=7))
    if kind=='wrong-scope':c['records'][1]['args']={'symbol':'ETHUSDT','limit':5}
    if kind=='wrong-window':c['records'][2]['args']['startTime']-=1
    if kind=='missing-maker':edit(c,2,lambda x:x['result'][0].pop('m'))
    if kind=='bad-normal':edit(c,2,lambda x:x['result'][0].update(nq='3'))
    if kind=='id-gap':edit(c,2,lambda x:x['result'][1].update(a=3))
    if kind=='raw-overlap':edit(c,2,lambda x:x['result'][1].update(f=3))
    if kind=='tape-future':edit(c,2,lambda x:x['result'][1].update(T=BASE+1800))
    if kind=='payload-mismatch':c['records'][0]['payload']='{}'
    if kind=='error':c['records'][0]['is_error']=True
    if kind=='saturated-no-page':edit(c,2,lambda x:x.update(result=[trade(i,100+i//2) for i in range(1,1001)]))
    with pytest.raises(ValueError):evaluate(c)

def test_duplicate_depth_counted_once_and_no_update_continuity_claim():
    c=fixture();d=copy.deepcopy(c['records'][0]);d.update(started_at=utc(BASE+100),received_at=utc(BASE+110));c['records'].insert(1,d)
    r=evaluate(c);assert r['duplicate_book_receipts']==1 and len(r['books'])==2
    assert r['depth_sequence_verified'] is False

def test_saturated_page_requires_contiguous_boundary_crossing():
    c=fixture();edit(c,2,lambda x:x.update(result=[trade(i,100+i//2) for i in range(1,1001)]))
    p=record('binance_get_futures_usds_compressed_aggregate_trades_list',dict(symbol='BTCUSDT',limit=1000,fromId=1001),1800,1900,{'result':[trade(1001,1400),trade(1002,1510),trade(1003,1520)]})
    c['records'].append(p);r=evaluate(c);assert r['footprint']['prints']==1001 and r['tape_rows_outside_window']==2
    edit(c,3,lambda x:x['result'][0].update(a=1002));with_error=copy.deepcopy(c)
    with pytest.raises(ValueError):evaluate(with_error)

def test_catalog_replay_and_tamper(tmp_path):
    raw=json.dumps(fixture()).encode();root=tmp_path/'state'
    with DatasetCatalog(root/'catalog.sqlite3',root/'manifests') as cat:
        first=archive_capture(raw,root,cat,bin_size=Decimal('1'));second=archive_capture(raw,root,cat,bin_size=Decimal('1'))
        assert first==second and len(cat.list_datasets())==1
        path=root/'depth_tape_archive'/(first['source_sha256']+'.json');path.write_bytes(b'bad')
        with pytest.raises(ValueError):archive_capture(raw,root,cat,bin_size=Decimal('1'))

def test_raw_trade_gap_keeps_coverage_unknown():
    c=fixture();edit(c,2,lambda x:x['result'][1].update(f=5,l=6))
    r=evaluate(c);assert r['raw_trade_id_gaps']==1 and not r['footprint']['window_complete']
    assert r['footprint']['reversal_context']['status']=='unavailable'

def test_normal_quantity_is_unknown_if_provider_omits_field():
    c=fixture();edit(c,2,lambda x:x['result'][0].pop('nq'))
    r=evaluate(c);assert r['normal_quantity'] is None and r['footprint']['total_volume']=='5'

def test_saturated_continuation_without_end_crossing_rejects():
    c=fixture();edit(c,2,lambda x:x.update(result=[trade(i,100+i//2) for i in range(1,1001)]))
    c['records'].append(record('binance_get_futures_usds_compressed_aggregate_trades_list',dict(symbol='BTCUSDT',limit=1000,fromId=1001),1800,1900,{'result':[trade(1001,1400)]}))
    with pytest.raises(ValueError,match='does not cross'):evaluate(c)

def test_catalog_replay_manifest_tamper(tmp_path):
    raw=json.dumps(fixture()).encode();root=tmp_path/'state'
    with DatasetCatalog(root/'catalog.sqlite3',root/'manifests') as cat:
        archive_capture(raw,root,cat,bin_size=Decimal('1'))
        path=next((root/'manifests').glob('*.json'));m=json.loads(path.read_text());m['metadata']['depth_sequence_verified']=True;path.write_text(json.dumps(m))
        with pytest.raises(ValueError,match='conflicting catalog'):archive_capture(raw,root,cat,bin_size=Decimal('1'))
