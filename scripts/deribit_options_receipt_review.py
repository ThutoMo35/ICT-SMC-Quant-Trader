"""Review a manifest of public Deribit expiry receipts (offline, no network)."""
import argparse
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
from pathlib import Path
import re

from ict_smc_quant.deribit_options import DeribitReceipt, normalize_expiry, MAX_BYTES, _unique, _constant
from ict_smc_quant.options_exposure import exposure_context


def _time(ms):
    if type(ms) is not int:raise ValueError('invalid receipt clock')
    return datetime(1970,1,1,tzinfo=timezone.utc)+timedelta(milliseconds=ms)


def review(manifest_path, *, after_filename='after.json'):
    p=Path(manifest_path)
    if p.stat().st_size>256*1024:raise ValueError('oversized manifest')
    m=json.loads(p.read_bytes(),object_pairs_hook=_unique,parse_constant=_constant)
    if m['status']!='captured' or m['product'] not in ('BTC_USDC','ETH_USDC'):
        raise ValueError('incomplete or unsupported source manifest')
    base=m['product'].split('_')[0]; receipts=m['receipts']
    if type(receipts) is not list or not 3<=len(receipts)<=63 or after_filename not in ('after.json','after-refresh.json'):
        raise ValueError('invalid receipt manifest scope')
    raw={};tickers=[]
    for r in receipts:
        name=r['filename']
        if type(name) is not str or not re.fullmatch(r'(?:before|after|after-refresh|ticker-[0-9]{2})\.json',name) or name in raw:
            raise ValueError('invalid or duplicate receipt file')
        f=p.parent/name
        if f.is_symlink() or not f.is_file() or not 0<f.stat().st_size<=MAX_BYTES:raise ValueError('invalid receipt path')
        data=f.read_bytes()
        if len(data)!=r['size'] or sha256(data).hexdigest()!=r['sha256']:raise ValueError('raw receipt digest mismatch')
        item=DeribitReceipt(r['path'],_time(r['started_ms']),_time(r['received_ms']),r['http_status'],data)
        raw[name]=item
        if name.startswith('ticker-'):tickers.append(item)
    if 'before.json' not in raw or after_filename not in raw:
        raise ValueError('requested inventory bracket missing')
    s=normalize_expiry(raw['before.json'],tuple(tickers),raw[after_filename],base=base,expiry=_time(m['expiry_ms']))
    return exposure_context(s,as_of=s.received_at,instrument=s.instrument,venue=s.venue)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('manifest',type=Path);p.add_argument('--after',choices=('after.json','after-refresh.json'),default='after.json');a=p.parse_args()
    try:
        result=review(a.manifest,after_filename=a.after)
    except (ValueError, OSError, KeyError, TypeError):
        result={'status':'receipt_review_unavailable','execution_authorized':False}
    print(json.dumps(result,indent=2,allow_nan=False))
    return 0 if result['status']=='observed_delayed_oi_sensitivity' else 1


if __name__=='__main__':raise SystemExit(main())
