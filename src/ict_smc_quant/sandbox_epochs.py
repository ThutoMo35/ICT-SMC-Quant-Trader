"""Deterministic Spot Testnet reset fixture review in existing telemetry events.

This is virtual quote-cash arithmetic over supplied complete fixture closing
records, NOT an authenticated Binance account/holdings valuation, broker fill,
reset detector or risk ledger. No cash transfers or order APIs exist here.
"""
from datetime import datetime, timedelta
from decimal import Decimal, localcontext
import json
import re

from .paper_attribution import canonical, digest

SOURCE='BINANCE_SPOT_TESTNET_FIXTURE'
EVENT='fixture_epoch_observation'
PRODUCT='spot_testnet'
MODE='fixture'
MAX_OBSERVATIONS=1000
MAX_RECORDS=1000


def _token(value):
    if type(value) is not str or not re.fullmatch(r'[A-Za-z0-9_.:-]{1,100}',value):raise ValueError('invalid fixture identity')
    return value


def component(fixture_id):
    # Never store the caller-supplied fixture identifier in public operational text.
    return 'spot-sandbox-epoch:'+digest([SOURCE,PRODUCT,MODE,_token(fixture_id)])


def _stamp(value):
    if type(value) is not str:raise ValueError('UTC fixture observation required')
    t=datetime.fromisoformat(value)
    if t.utcoffset()!=timedelta(0):raise ValueError('UTC fixture observation required')
    return t.isoformat(timespec='microseconds')


def _format(value):
    with localcontext() as ctx:
        ctx.prec=50
        return format(value.normalize(),'f') if value else '0'


def _amount(value, *, balance=False):
    if type(value) is not str or not re.fullmatch(r'-?[0-9]{1,12}(?:\.[0-9]{1,8})?',value):raise ValueError('finite decimal string required')
    x=Decimal(value)
    if balance and x<0:raise ValueError('negative fixture cash balance')
    return _format(x)


def normalize(o):
    keys={'source','product','mode','currency','observed_at_utc','balance','history_complete','closed_records','reset_evidence'}
    if (type(o) is not dict or set(o)!=keys or (o['source'],o['product'],o['mode'],o['currency'])!=(SOURCE,PRODUCT,MODE,'USDT')
            or type(o['history_complete']) is not bool or type(o['closed_records']) is not list or len(o['closed_records'])>MAX_RECORDS):
        raise ValueError('explicit sandbox fixture scope and complete-history flag required')
    observed=_stamp(o['observed_at_utc']);balance=_amount(o['balance'],balance=True);records=[];ids=set()
    for r in o['closed_records']:
        if type(r) is not dict or set(r)!={'event_id','closed_at_utc','net_pnl'}:raise ValueError('invalid closed fixture record')
        ident=_token(r['event_id']);closed=_stamp(r['closed_at_utc']);pnl=_amount(r['net_pnl'])
        if ident in ids or closed>observed:raise ValueError('duplicate or future fixture closing event')
        ids.add(ident);records.append(dict(event_id=ident,closed_at_utc=closed,net_pnl=pnl))
    records.sort(key=lambda r:(r['closed_at_utc'],r['event_id']))
    marker=o['reset_evidence']
    if marker is not None:
        if (type(marker) is not dict or set(marker)!={'source','marker_id','prior_epoch_id','discontinuity_receipt_id','reset_at_utc'}
                or marker['source']!='SYNTHETIC_RESET_FIXTURE'):
            raise ValueError('explicit synthetic reset corroboration required')
        marker=dict(source=marker['source'],marker_id=_token(marker['marker_id']),prior_epoch_id=_token(marker['prior_epoch_id']),
                    discontinuity_receipt_id=_token(marker['discontinuity_receipt_id']),reset_at_utc=_stamp(marker['reset_at_utc']))
    return dict(source=SOURCE,product=PRODUCT,mode=MODE,currency='USDT',observed_at_utc=observed,balance=balance,
                history_complete=o['history_complete'],closed_records=records,reset_evidence=marker)


def receipt(scope,previous,o):
    return dict(schema='spot-sandbox-epoch-fixture-v1',scope=scope,prior_receipt_id=previous,observation=normalize(o))


def _net(records):
    return sum((Decimal(r['net_pnl']) for r in records),Decimal(0))


def _epoch(scope,ident,o,reset=None):
    return dict(epoch_id=digest([scope,ident]),opened_at_utc=o['observed_at_utc'],starting_balance=o['balance'],
                last_accepted_at_utc=o['observed_at_utc'],last_accepted_balance=o['balance'],records=[],reset_marker_id=reset)


def _projection(scope,epochs,status,last,gap):
    reports=[]
    for e in epochs:
        net=_net(e['records']);start=Decimal(e['starting_balance'])
        with localcontext() as ctx:
            ctx.prec=30
            pct=_format(net/start*100) if e['records'] else None
        reports.append(dict(epoch_id=e['epoch_id'],opened_at_utc=e['opened_at_utc'],starting_balance=e['starting_balance'],
                            last_accepted_balance=e['last_accepted_balance'],closed_record_count=len(e['records']),net_pnl=_format(net),return_pct=pct,
                            reset_marker_id=e['reset_marker_id']))
    return dict(status=status,scope_id=scope,source=SOURCE,product=PRODUCT,evidence_mode='SYNTHETIC_FIXTURE_ONLY',currency='USDT',
                epochs=reports,known_fixture_net_pnl=_format(sum((_net(e['records']) for e in epochs),Decimal(0))) if reports else None,
                uninterrupted_return_pct=reports[0]['return_pct'] if len(reports)==1 and gap is None else None,
                continuity_verified_within_fixture=bool(reports) and gap is None and len(reports)==1,
                current_epoch_fixture_reconciled=bool(reports) and gap is None,
                cross_epoch_continuity_verified=False,unresolved_discontinuity=gap,last_receipt_id=last,
                actual_broker_fill_verified=False,actual_account_reconciled=False,risk_authorized=False,execution_authorized=False)


def replay(scope,entries):
    """Recompute account-scoped fixture state from the immutable receipt chain."""
    if len(entries)>MAX_OBSERVATIONS:raise ValueError('fixture observation limit exceeded')
    epochs=[];markers=set();previous=None;previous_time=None;gap=None;status='not_observed'
    for ident,body in entries:
        if (type(body) is not dict or body.get('scope')!=scope or body.get('prior_receipt_id')!=previous
                or body.get('schema')!='spot-sandbox-epoch-fixture-v1' or digest(body)!=ident):
            raise ValueError('fixture receipt chain integrity failure')
        o=normalize(body['observation'])
        if o!=body['observation'] or previous_time is not None and o['observed_at_utc']<=previous_time:
            raise ValueError('fixture receipt chronology or integrity failure')
        observed=o['observed_at_utc'];bal=o['balance'];records=o['closed_records'];mark=o['reset_evidence']
        if not epochs:
            if not o['history_complete'] or records or Decimal(bal)<=0 or mark is not None:
                raise ValueError('initial fixture baseline must be positive with complete empty history')
            epochs.append(_epoch(scope,ident,o));status='fixture_baseline_observed'
        else:
            e=epochs[-1]
            if mark is not None:
                if (gap is None or mark['prior_epoch_id']!=e['epoch_id'] or mark['discontinuity_receipt_id']!=gap['receipt_id']
                        or mark['marker_id'] in markers or not e['last_accepted_at_utc']<mark['reset_at_utc']<=gap['observed_at_utc']
                        or not o['history_complete'] or records or Decimal(bal)<=0 or bal!=gap['observed_balance']):
                    raise ValueError('reset requires linked corroborated synthetic discontinuity and clean baseline')
                markers.add(mark['marker_id']);epochs.append(_epoch(scope,ident,o,mark['marker_id']));gap=None;status='fixture_reset_epoch_started'
            else:
                old=e['records'];prior_ids={r['event_id'] for x in epochs[:-1] for r in x['records']}
                # A complete history must be an exact append-only prefix; old
                # epoch IDs or out-of-order new events cannot be booked twice.
                continuous=(o['history_complete'] and len(records)>=len(old) and records[:len(old)]==old
                            and all(r['closed_at_utc']>e['last_accepted_at_utc'] and r['event_id'] not in prior_ids for r in records[len(old):])
                            and Decimal(bal)==Decimal(e['starting_balance'])+_net(records))
                if not continuous:
                    gap=dict(receipt_id=ident,observed_at_utc=observed,observed_balance=bal,
                             reason='incomplete_or_changed_history_or_unexplained_balance')
                    status='continuity_unknown'
                else:
                    e['records']=records;e['last_accepted_at_utc']=observed;e['last_accepted_balance']=bal
                    gap=None;status='fixture_continuity_reconciled'
        previous=ident;previous_time=observed
    return _projection(scope,epochs,status,previous,gap)


def read_events(db,scope):
    rows=db.execute('SELECT event_key,observed_at_utc,source,event_type,raw_json FROM operational_events WHERE component=? ORDER BY id LIMIT ?',
                    (scope,MAX_OBSERVATIONS+1)).fetchall()
    if len(rows)>MAX_OBSERVATIONS:raise ValueError('fixture observation limit exceeded')
    result=[]
    for r in rows:
        try:
            body=json.loads(r['raw_json'])
            if (r['source']!=SOURCE or r['event_type']!=EVENT or r['raw_json']!=canonical(body)
                    or body['observation']['observed_at_utc']!=r['observed_at_utc']):
                raise ValueError('fixture event integrity failure')
        except (KeyError,TypeError,ValueError) as exc:raise ValueError('fixture event integrity failure') from exc
        result.append((r['event_key'],body))
    return result
