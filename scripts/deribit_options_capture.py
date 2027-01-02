"""Capture one public linear USDC expiry with bounded HTTPS GETs; no credentials."""
import argparse
from datetime import datetime,timezone
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import time

from ict_smc_quant.deribit_options import DeribitReceipt, INVENTORY, MAX_BYTES, MONTHS, _read, _listing
from ict_smc_quant.options_exposure import exposure_context
from deribit_options_receipt_review import review

HOST='https://www.deribit.com/api/v2/public/'


def capture(base, expiry, directory, *, run=subprocess.run, clock_ns=time.time_ns, monotonic=time.monotonic, sleep=time.sleep):
    if base not in ('BTC','ETH') or expiry.tzinfo!=timezone.utc or expiry.hour!=8 or expiry.minute or expiry.second or expiry.microsecond:
        raise ValueError('explicit BTC or ETH USDC expiry at 08:00 UTC required')
    if expiry.timestamp()*1000<=clock_ns()//1000000+30*60*1000:raise ValueError('expired or settling option')
    root=Path(directory);root.mkdir(parents=True,exist_ok=False)
    expiry_ms=int(expiry.timestamp()*1000)
    underlying=base+'_USDC-'+str(expiry.day)+MONTHS[expiry.month-1]+str(expiry.year%100).zfill(2)
    m={'status':'capturing','source':'Deribit public production read-only','product':base+'_USDC','underlying':underlying,'expiry_ms':expiry_ms,'receipts':[]}
    manifest=root/'manifest.json'
    def save():manifest.write_text(json.dumps(m,indent=2,allow_nan=False)+'\n',encoding='utf-8')
    def get(path,name):
        dest=root/name;start=clock_ns()//1000000
        # --disable disables user curlrc (which could add auth or redirects).
        # Default verified TLS, fixed host, no redirect, public data only.
        p=run(['curl','--disable','--silent','--show-error','--proto','=https','--max-redirs','0','--connect-timeout','4','--max-time','10',
               '--max-filesize',str(MAX_BYTES),'-H','Cache-Control: no-cache','--output',str(dest),'--write-out','%{http_code}',HOST+path],capture_output=True,timeout=12)
        end=clock_ns()//1000000;size=dest.stat().st_size if dest.exists() else 0
        if size>MAX_BYTES:raise ValueError('oversized public response')
        raw=dest.read_bytes() if size else b''; status=int(p.stdout) if p.stdout.isdigit() else None
        m['receipts'].append(dict(path=path,filename=name,started_ms=start,received_ms=end,http_status=status,sha256=sha256(raw).hexdigest(),size=size));save()
        if p.returncode or status!=200:raise ValueError('public transport unavailable')
        return DeribitReceipt(path,datetime.fromtimestamp(start/1000,timezone.utc),datetime.fromtimestamp(end/1000,timezone.utc),status,raw)
    try:
        first=get(INVENTORY,'before.json');data,provider,_=_read(first,INVENTORY)
        ids=sorted(_listing(data,base,expiry,underlying,provider));m['expected_ids']=ids;save()
        for i,name in enumerate(ids):
            start=monotonic();path='ticker?instrument_name='+name
            r=get(path,f'ticker-{i:02d}.json');_read(r,path)
            sleep(max(0,1.1-(monotonic()-start)))
        get(INVENTORY,'after.json');m['status']='captured';save()
        return review(manifest)
    except (ValueError,OSError,subprocess.SubprocessError,KeyError,TypeError,AttributeError,OverflowError,RecursionError):
        if m['status']!='captured':m['status']='blocked';save()
        return {'status':'capture_or_bracket_unavailable','receipt_count':len(m['receipts']),'execution_authorized':False}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--base',choices=('BTC','ETH'),required=True);p.add_argument('--expiry',required=True,help='YYYY-MM-DD');p.add_argument('--out',type=Path,required=True);a=p.parse_args()
    expiry=datetime.strptime(a.expiry,'%Y-%m-%d').replace(hour=8,tzinfo=timezone.utc)
    result=capture(a.base,expiry,a.out);print(json.dumps(result,indent=2,allow_nan=False))
    return 0 if result['status']=='observed_delayed_oi_sensitivity' else 1


if __name__=='__main__':raise SystemExit(main())
