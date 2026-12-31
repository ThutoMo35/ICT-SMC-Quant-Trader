"""Normalize bounded public Deribit linear USDC expiry receipts, no private API.

The public ticker's OI is base-coin amount, delayed by eight hours; its
separate measurement timestamp is not supplied. Never substitute spot or
inverse options, multiply base amount by contract size, or infer dealer sign.
"""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from hashlib import sha256
import json
import re

from .options_exposure import DelayedExpirySnapshot, DelayedOptionRow, _number, _utc

INVENTORY='get_instruments?currency=USDC&kind=option&expired=false'
VENUE='DERIBIT_USDC_OPTIONS'
MAX_BYTES=8*1024*1024
MONTHS=('JAN','FEB','MAR','APR','MAY','JUN','JUL','AUG','SEP','OCT','NOV','DEC')


@dataclass(frozen=True)
class DeribitReceipt:
    path: str
    started_at: datetime
    received_at: datetime
    http_status: int
    body: bytes


def _unique(pairs):
    obj={}
    for k,v in pairs:
        if k in obj:raise ValueError('duplicate JSON key')
        obj[k]=v
    return obj


def _constant(_):raise ValueError('non-finite JSON')


def _clock(n, *, micros=False):
    if type(n) is not int or not 0<n<2**63:raise ValueError('invalid provider clock')
    return datetime(1970,1,1,tzinfo=timezone.utc)+timedelta(microseconds=n if micros else n*1000)


def _d(n):
    if type(n) not in (int,Decimal):raise ValueError('invalid provider number')
    v=Decimal(n)
    if not _number(v):raise ValueError('out-of-bounds provider number')
    return v


def _read(r,path):
    if (type(r) is not DeribitReceipt or r.path!=path or type(r.http_status) is not int or r.http_status!=200
            or type(r.body) is not bytes or not 0<len(r.body)<=MAX_BYTES
            or not _utc(r.started_at) or not _utc(r.received_at)
            or not timedelta(0)<=r.received_at-r.started_at<=timedelta(seconds=15)):
        raise ValueError('invalid source receipt')
    envelope=json.loads(r.body,parse_float=Decimal,parse_constant=_constant,object_pairs_hook=_unique)
    if type(envelope) is not dict or envelope.get('jsonrpc')!='2.0' or envelope.get('testnet') is not False or 'error' in envelope:
        raise ValueError('invalid production response')
    entered,exited=(_clock(envelope[k],micros=True) for k in ('usIn','usOut'))
    if not r.started_at-timedelta(seconds=60)<=entered<=exited<=r.received_at:
        raise ValueError('invalid or cached source clock')
    return envelope['result'],exited,sha256(r.body).hexdigest()


def _listing(rows,base,expiry,underlying,when):
    if type(rows) is not list or not 0<len(rows)<=20000:raise ValueError('invalid inventory')
    selected={};economic=set();ids=set()
    for row in rows:
        if row.get('base_currency')!=base or _clock(row['expiration_timestamp'])!=expiry:continue
        name=row['instrument_name'];kind=row['option_type'];strike=_d(row['strike']);size=_d(row['contract_size'])
        if (row.get('instrument_type')!='linear' or row.get('kind')!='option' or row.get('is_active') is not True or row.get('state')!='open'
                or any(row.get(k)!='USDC' for k in ('counter_currency','quote_currency','settlement_currency'))
                or row.get('price_index')!=base.lower()+'_usdc' or _clock(row['creation_timestamp'])>when
                or kind not in ('call','put') or strike<=0 or size!=1
                or type(name) is not str or name!=underlying+'-'+format(strike.normalize(),'f')+'-'+kind[0].upper()
                or name in selected or (strike,kind) in economic or type(row['instrument_id']) is not int or row['instrument_id']<=0 or row['instrument_id'] in ids):
            raise ValueError('invalid or duplicate linear expiry contract')
        selected[name]=(strike,kind,size,row['instrument_id']);economic.add((strike,kind));ids.add(row['instrument_id'])
    if not 1<=len(selected)<=60:raise ValueError('empty or oversized expiry')
    return selected


def normalize_expiry(before,tickers,after,*,base,expiry):
    """Require matched inventory bracketing all tickers from one exact expiry.

    Endpoint contents and clocks are provider-reported, not independent
    attestation. A mismatch, incomplete capture or stale data fails closed.
    """
    try:
        if (base not in ('BTC','ETH') or not _utc(expiry) or expiry.hour!=8 or expiry.minute or expiry.second or expiry.microsecond
                or expiry<=after.received_at+timedelta(minutes=30)):
            raise ValueError('invalid expiry scope')
        underlying=base+'_USDC-'+str(expiry.day)+MONTHS[expiry.month-1]+str(expiry.year%100).zfill(2)
        initial,t0,h0=_read(before,INVENTORY);final,t1,h1=_read(after,INVENTORY)
        if not (t0<t1<=after.received_at and before.received_at<=after.started_at<=after.received_at) or after.received_at-before.started_at>timedelta(minutes=10):
            raise ValueError('inventory bracket unavailable')
        start=_listing(initial,base,expiry,underlying,t0);end=_listing(final,base,expiry,underlying,t1)
        if start!=end or type(tickers) is not tuple or len(tickers)!=len(start):raise ValueError('incomplete or changed expiry inventory')
        rows=[];seen=set();prior=before.received_at
        for r in tickers:
            if not r.path.startswith('ticker?instrument_name='):raise ValueError('unexpected route')
            name=r.path.removeprefix('ticker?instrument_name=')
            if name not in start or name in seen or not prior<=r.started_at<=r.received_at<=after.started_at:
                raise ValueError('ticker scope, duplicate or chronology')
            data,event,sha=_read(r,'ticker?instrument_name='+name);stamp=_clock(data['timestamp'])
            if (data['instrument_name']!=name or data['underlying_index']!=underlying or data['state']!='open'
                    or not t0<=event<=t1 or not r.started_at-timedelta(minutes=2)<=stamp<=event<=r.received_at
                    or after.received_at-stamp>timedelta(minutes=15)):
                raise ValueError('wrong forward or stale ticker')
            strike,kind,size,_=start[name];delta,gamma,oi,price=map(_d,(data['greeks']['delta'],data['greeks']['gamma'],data['open_interest'],data['underlying_price']))
            if not (0<=delta<=1 if kind=='call' else -1<=delta<=0) or gamma<0 or oi<0 or price<=0:
                raise ValueError('invalid sensitivity fields')
            rows.append(DelayedOptionRow(name,strike,kind,size,delta,gamma,oi,price,stamp,r.received_at,sha));seen.add(name);prior=r.received_at
        return DelayedExpirySnapshot(underlying,VENUE,'USDC',expiry,tuple(sorted(start)),tuple(sorted(rows,key=lambda r:r.contract_id)),after.received_at,h0,h1,before.received_at,after.received_at)
    except (KeyError,TypeError,AttributeError,OverflowError,InvalidOperation,RecursionError) as exc:
        raise ValueError('malformed expiry receipts') from exc
