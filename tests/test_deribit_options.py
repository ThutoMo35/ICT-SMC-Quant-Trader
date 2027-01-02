from dataclasses import replace
from datetime import datetime, timezone, timedelta
from decimal import Decimal as D
import json
import pytest
from ict_smc_quant.deribit_options import DeribitReceipt, normalize_expiry
from ict_smc_quant.options_exposure import exposure_context

T=datetime(2026,12,31,13,tzinfo=timezone.utc)
E=datetime(2027,1,4,8,tzinfo=timezone.utc)
U='BTC_USDC-4JAN27'
P='get_instruments?currency=USDC&kind=option&expired=false'

def receipt(path,result,when,**kw):
    stamp=int(when.timestamp()*1000000)
    data=dict(jsonrpc='2.0',testnet=False,usIn=stamp-1000,usOut=stamp,result=result)|kw
    return DeribitReceipt(path,when-timedelta(seconds=1),when+timedelta(seconds=1),200,json.dumps(data).encode())

def fixture():
    rows=[];ticks=[]
    for i,kind in enumerate(('call','put')):
        name=U+'-50000-'+kind[0].upper()
        row=dict(instrument_id=11+i,instrument_name=name,base_currency='BTC',counter_currency='USDC',quote_currency='USDC',settlement_currency='USDC',instrument_type='linear',kind='option',is_active=True,state='open',price_index='btc_usdc',expiration_timestamp=int(E.timestamp()*1000), creation_timestamp=int((T-timedelta(days=1)).timestamp()*1000),strike=50000,option_type=kind,contract_size=1, min_trade_amount=.01)
        rows.append(row);event=T+timedelta(seconds=3+i*3)
        data=dict(instrument_name=name,state='open',timestamp=int(event.timestamp()*1000),underlying_index=U,underlying_price=50000+i*100,open_interest=1.25+i*1.5,greeks={'delta':.5 if i==0 else -.4,'gamma':.0002})
        ticks.append(receipt('ticker?instrument_name='+name,data,event))
    return receipt(P,rows,T),tuple(ticks),receipt(P,rows,T+timedelta(seconds=10))

def result(b,t,a):
    snapshot=normalize_expiry(b,t,a,base='BTC',expiry=E)
    return exposure_context(snapshot,as_of=a.received_at,instrument=U,venue='DERIBIT_USDC_OPTIONS')

def test_actual_units_and_delayed_oi_are_explicit():
    r=result(*fixture());assert r['status']=='observed_delayed_oi_sensitivity'
    assert D(r['gross_oi_delta_notional'])==D('1.25')*D('.5')*D(50000)+D('2.75')*D('.4')*D(50100)
    assert D(r['gross_oi_gamma_notional_per_1pct'])==D('.0002')*D('.01')*(D('1.25')*D(50000)**2+D('2.75')*D(50100)**2)
    assert r['oi_as_of'] is None and r['oi_delay_hours']==8 and r['scope']=='single_expiry'
    assert r['signed_inventory_delta_notional'] is None and r['dealer_net_gamma'] is None and not r['execution_authorized']

@pytest.mark.parametrize('case',['missing','duplicate','changed_listing','different_underlying','inverse','future','testnet','stale','wrong_path','http_failure','bad_oi','wrong_multiplier','cached_inventory'])
def test_bad_or_incomplete_receipt_rejected(case):
    b,t,a=fixture(); x=json.loads(t[0].body); m=json.loads(a.body)
    if case=='missing': t=t[:1]
    elif case=='duplicate': t=(t[0],t[0])
    elif case=='changed_listing': m['result'].pop();a=replace(a,body=json.dumps(m).encode())
    elif case=='different_underlying': x['result']['underlying_index']='BTC-PERPETUAL'
    elif case=='inverse': m['result'][0]['instrument_type']='inverse';a=replace(a,body=json.dumps(m).encode())
    elif case=='future': x['result']['timestamp']+=10000
    elif case=='testnet': x['testnet']=True
    elif case=='stale': x['result']['timestamp']-=3600000
    elif case=='wrong_path': t=(replace(t[0],path='private/get_positions'),t[1])
    elif case=='http_failure': t=(replace(t[0],http_status=429),t[1])
    elif case=='bad_oi': x['result']['open_interest']=-1
    elif case=='wrong_multiplier': m['result'][0]['contract_size']=100;a=replace(a,body=json.dumps(m).encode())
    elif case=='cached_inventory': m['usOut']=json.loads(b.body)['usOut']; m['usIn']=m['usOut']-1;a=replace(a,body=json.dumps(m).encode())
    if case in ('different_underlying','future','testnet','stale','bad_oi'):t=(replace(t[0],body=json.dumps(x).encode()),t[1])
    with pytest.raises(ValueError): normalize_expiry(b,t,a,base='BTC',expiry=E)

def test_runtime_context_rejects_substituting_spot_or_expired_receipt():
    b,t,a=fixture();s=normalize_expiry(b,t,a,base='BTC',expiry=E)
    for inst,venue,when in [('BTCUSDT','BINANCE_FUTURES_USDM',a.received_at),(U,'DERIBIT_USDC_OPTIONS',a.received_at+timedelta(minutes=16))]:
        r=exposure_context(s,as_of=when,instrument=inst,venue=venue)
        assert r['status']=='unavailable' and r['gross_oi_delta_notional'] is None


def test_direct_delayed_fixture_cannot_relabel_underlying():
    b,t,a=fixture();s=normalize_expiry(b,t,a,base='BTC',expiry=E)
    wrong=replace(s,instrument='XAUUSD')
    r=exposure_context(wrong,as_of=a.received_at,instrument='XAUUSD',venue=s.venue)
    assert r['status']=='unavailable' and r['gross_oi_delta_notional'] is None

def test_delayed_receipt_inventory_source_event_must_follow_tickers():
    b,t,a=fixture();m=json.loads(a.body);m['usOut']=int((T+timedelta(seconds=5)).timestamp()*1000000);m['usIn']=m['usOut']-1
    with pytest.raises(ValueError):normalize_expiry(b,t,replace(a,body=json.dumps(m).encode()),base='BTC',expiry=E)


def test_offline_receipt_review_checks_raw_hash(tmp_path):
    import importlib.util
    from pathlib import Path
    from hashlib import sha256
    spec=importlib.util.spec_from_file_location('deribit_review',Path(__file__).parents[1]/'scripts/deribit_options_receipt_review.py')
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
    b,t,a=fixture();receipts=[]
    for name,r in zip(('before.json','ticker-00.json','ticker-01.json','after.json'),(b,*t,a)):
        (tmp_path/name).write_bytes(r.body)
        receipts.append(dict(filename=name,path=r.path,started_ms=int(r.started_at.timestamp()*1000),received_ms=int(r.received_at.timestamp()*1000),http_status=r.http_status,size=len(r.body),sha256=sha256(r.body).hexdigest()))
    m=tmp_path/'manifest.json';m.write_text(json.dumps(dict(status='captured',product='BTC_USDC',expiry_ms=int(E.timestamp()*1000),receipts=receipts)))
    assert mod.review(m)['status']=='observed_delayed_oi_sensitivity'
    with pytest.raises(ValueError,match='bracket missing'):mod.review(m,after_filename='after-refresh.json')
    (tmp_path/'ticker-00.json').write_bytes(b'{}')
    with pytest.raises(ValueError,match='digest mismatch'):mod.review(m)


def test_public_capture_fixed_get_no_keys_or_redirects(tmp_path,monkeypatch):
    import importlib.util,sys
    from pathlib import Path
    from types import SimpleNamespace
    scripts=Path(__file__).parents[1]/'scripts';monkeypatch.syspath_prepend(str(scripts))
    spec=importlib.util.spec_from_file_location('deribit_capture',scripts/'deribit_options_capture.py');mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
    b,t,a=fixture();events=iter((b,*t,a));clock=iter([int(T.timestamp()*1e9),*[int(x.timestamp()*1e9) for r in (b,*t,a) for x in (r.started_at,r.received_at)]])
    calls=[]
    def run(args,**kwargs):
        r=next(events);calls.append(args[-1]);assert args[:2]==['curl','--disable'] and args[-1]==mod.HOST+r.path
        assert '--location' not in args and '-L' not in args and '--max-redirs' in args
        Path(args[args.index('--output')+1]).write_bytes(r.body)
        return SimpleNamespace(stdout=b'200',returncode=0)
    result=mod.capture('BTC',E,tmp_path/'capture',run=run,clock_ns=lambda:next(clock),monotonic=lambda:0,sleep=lambda _:None)
    assert result['status']=='observed_delayed_oi_sensitivity' and len(calls)==4


def test_capture_stops_on_http_200_provider_rate_limit(tmp_path,monkeypatch):
    import importlib.util
    from pathlib import Path
    from types import SimpleNamespace
    scripts=Path(__file__).parents[1]/'scripts';monkeypatch.syspath_prepend(str(scripts))
    spec=importlib.util.spec_from_file_location('deribit_capture_limit',scripts/'deribit_options_capture.py');mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
    b,t,a=fixture();calls=[];clock=iter([int(T.timestamp()*1e9),*[int(x.timestamp()*1e9) for r in (b,t[0]) for x in (r.started_at,r.received_at)]])
    def run(args,**kwargs):
        calls.append(args[-1]); Path(args[args.index('--output')+1]).write_bytes(b.body if len(calls)==1 else b'{"jsonrpc":"2.0","error":{"code":10028},"testnet":false}')
        return SimpleNamespace(stdout=b'200',returncode=0)
    r=mod.capture('BTC',E,tmp_path/'blocked',run=run,clock_ns=lambda:next(clock),monotonic=lambda:0,sleep=lambda _:None)
    assert len(calls)==2 and r['status']=='capture_or_bracket_unavailable' and not r['execution_authorized']
