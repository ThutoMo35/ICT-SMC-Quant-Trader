from datetime import datetime, timezone
import json
import pytest

from ict_smc_quant.binance_sandbox import probe, _fetch, SandboxError

NOW = 1798718400000


def fixture(product, *, stamp=NOW, status=200, wrong=False, crossed=False, bad_filter=False):
    calls = []
    def fetch(host, path):
        calls.append((host, path))
        if path.endswith('/time'):
            return status, {'x-mbx-used-weight-1m':'1','retry-after':'60'}, json.dumps({'serverTime':NOW}).encode()
        if 'exchangeInfo' in path:
            row = {'symbol':'ETHUSDT' if wrong else 'BTCUSDT','status':'TRADING','baseAsset':'BTC','quoteAsset':'USDT',
                   'filters':[{'filterType':'PRICE_FILTER','tickSize':'0.01','minPrice':'0.01','maxPrice':'1000000'},
                              {'filterType':'LOT_SIZE','minQty':'0.001','maxQty':'100','stepSize':'0.001'},
                              {'filterType':'MIN_NOTIONAL',('notional' if product=='usdm_demo' else 'minNotional'):'NaN' if bad_filter else '5'}]}
            if product=='usdm_demo': row.update(contractType='PERPETUAL',marginAsset='USDT')
            else: row['isSpotTradingAllowed']=True
            data={'symbols':[row], 'rateLimits':[{'rateLimitType':'REQUEST_WEIGHT','interval':'MINUTE','intervalNum':1,'limit':2400}]}
        else:
            data={'lastUpdateId':123,'bids':[['100','1'],['99','2']], 'asks':[['99' if crossed else '101','1'],['102','2']]}
            if product=='usdm_demo': data.update(T=stamp,E=stamp)
        return 200,{'x-mbx-used-weight-1m':'4'},json.dumps(data).encode()
    return fetch,calls

@pytest.mark.parametrize('product,host,prefix,expected', [('spot_testnet','testnet.binance.vision','/api/v3','timestamp_unavailable'),('usdm_demo','demo-fapi.binance.com','/fapi/v1','provider_timestamp_fresh')])
def test_read_only_scoped_preflight(product,host,prefix,expected):
    fetch,calls=fixture(product)
    report=probe(product,'BTCUSDT',fetch=fetch,clock_ms=lambda:NOW)
    assert report['status']=='sandbox_preflight_observed'
    assert report['quote_freshness']==expected
    assert report['environment']=='sandbox' and report['spread']=='1'
    assert report['account_verified'] is False and report['order_authority'] is False
    assert report['production_market_evidence'] is False
    assert [h for h,_ in calls]==[host]*3
    assert all(p.startswith(prefix+'/') for _,p in calls)
    assert len(report['receipts'])==3 and all(len(x['body_sha256'])==64 for x in report['receipts'])
    assert report['filters']['step_size']=='0.001'

@pytest.mark.parametrize('product,symbol',[('spot','BTCUSDT'),('usdm_demo','BTCUSDT&foo=bar'),('https://evil.example','BTCUSDT')])
def test_invalid_scope_rejected_before_fetch(product,symbol):
    fetch,calls=fixture(product)
    with pytest.raises(ValueError): probe(product,symbol,fetch=fetch,clock_ms=lambda:NOW)
    assert not calls

@pytest.mark.parametrize('kwargs,stage',[({'wrong':True},'exchange_info'),({'bad_filter':True},'exchange_info'),({'crossed':True},'depth')])
def test_invalid_metadata_or_depth_fails_closed(kwargs,stage):
    fetch,calls=fixture('usdm_demo',**kwargs)
    report=probe('usdm_demo','BTCUSDT',fetch=fetch,clock_ms=lambda:NOW)
    assert report['status']=='sandbox_preflight_blocked' and report['failed_stage']==stage
    assert report['order_authority'] is False

@pytest.mark.parametrize('stamp',[NOW-10001,NOW+10001])
def test_stale_future_depth_not_eligible(stamp):
    fetch,_=fixture('usdm_demo',stamp=stamp)
    report=probe('usdm_demo','BTCUSDT',fetch=fetch,clock_ms=lambda:NOW)
    assert report['status']=='sandbox_preflight_blocked' and report['failed_stage']=='depth'

@pytest.mark.parametrize('status',[429,418,302,401,451])
def test_http_failure_no_retry(status):
    fetch,calls=fixture('spot_testnet',status=status)
    report=probe('spot_testnet','BTCUSDT',fetch=fetch,clock_ms=lambda:NOW)
    assert report['status']=='sandbox_preflight_blocked' and len(calls)==1
    assert report['receipts'][0]['http_status']==status
    assert report['order_authority'] is False

def test_transport_no_arbitrary_host_or_order_path():
    with pytest.raises(ValueError): _fetch('api.binance.com','/api/v3/time')
    with pytest.raises(ValueError): _fetch('testnet.binance.vision','/api/v3/order')
    with pytest.raises(ValueError): _fetch('testnet.binance.vision','/fapi/v1/time')


def test_no_depth_request_when_weight_budget_exhausted():
    fetch,calls=fixture('spot_testnet')
    def near_limit(host,path):
        status,headers,raw=fetch(host,path)
        if 'exchangeInfo' in path: headers['x-mbx-used-weight-1m']='2395'
        return status,headers,raw
    report=probe('spot_testnet','BTCUSDT',fetch=near_limit,clock_ms=lambda:NOW)
    assert report['reason']=='weight_budget_exhausted' and len(calls)==2


def test_duplicate_json_keys_and_clock_offset_fail_closed():
    for body in (b'{"serverTime":1798718400000,"serverTime":1798718400000}', b'{"serverTime":1}', b'{"serverTime":NaN}'):
        report=probe('spot_testnet','BTCUSDT',fetch=lambda *a:(200,{},body),clock_ms=lambda:NOW)
        assert report['status']=='sandbox_preflight_blocked' and report['failed_stage']=='time'


def test_unavailable_transport_keeps_attempt_receipt():
    def unavailable(*args): raise OSError('secret or arbitrary diagnostic')
    r=probe('usdm_demo','BTCUSDT',fetch=unavailable,clock_ms=lambda:NOW)
    assert r['reason']=='transport_unavailable' and r['receipts'][0]['http_status'] is None
    assert r['receipts'][0]['body_sha256'] is None and 'secret' not in json.dumps(r)


def test_default_transport_fixed_get_tls_no_auth_no_follow(monkeypatch):
    import ssl
    from ict_smc_quant import binance_sandbox
    events=[]
    class Response:
        status=302
        def getheaders(self): return [('Location','https://api.binance.com/api/v3/order')]
        def read(self,size): return b''
    class Connection:
        def __init__(self,host,*,timeout,context):
            assert host=='testnet.binance.vision' and context.verify_mode==ssl.CERT_REQUIRED and context.check_hostname
            events.append(('connect',host))
        def request(self,method,path,headers):
            assert method=='GET' and path=='/api/v3/time'
            assert not any('key' in k.lower() or 'auth' in k.lower() for k in headers)
            events.append(('request',path))
        def getresponse(self): return Response()
        def close(self): events.append(('close',))
    monkeypatch.setattr(binance_sandbox.http.client,'HTTPSConnection',Connection)
    r=probe('spot_testnet','BTCUSDT',clock_ms=lambda:NOW)
    assert r['status']=='sandbox_preflight_blocked' and r['observed_transport'] is True
    assert events==[('connect','testnet.binance.vision'),('request','/api/v3/time'),('close',)]


@pytest.mark.parametrize('status,code',[('sandbox_preflight_blocked',1),('sandbox_preflight_observed',0)])
def test_cli_exit_code_matches_receipt_status(status,code,monkeypatch,capsys):
    import sys
    from ict_smc_quant import binance_sandbox
    monkeypatch.setattr(sys,'argv',['binance_sandbox','--product','spot_testnet','--symbol','BTCUSDT'])
    monkeypatch.setattr(binance_sandbox,'probe',lambda *a:{'status':status})
    assert binance_sandbox.main()==code
    assert json.loads(capsys.readouterr().out)['status']==status
