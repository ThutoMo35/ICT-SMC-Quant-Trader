from datetime import datetime,timezone,timedelta
from pathlib import Path
import sqlite3,json
import pytest
from ict_smc_quant.telemetry import TelemetryStore

T=datetime(2026,12,31,14,tzinfo=timezone.utc)
S='case-a'

def obs(n,balance,records=(),*,complete=True,marker=None):
    return {'source':'BINANCE_SPOT_TESTNET_FIXTURE','product':'spot_testnet','mode':'fixture','currency':'USDT','observed_at_utc':(T+timedelta(minutes=n)).isoformat(),'balance':balance,'history_complete':complete,'closed_records':list(records),'reset_evidence':marker}

def trade(n,id,amount):return {'event_id':id,'closed_at_utc':(T+timedelta(minutes=n)).isoformat(),'net_pnl':amount}

def build(tmp_path):
    store=TelemetryStore(tmp_path/'telemetry.sqlite3')
    a=store.record_spot_epoch_fixture(S,obs(0,'1000'))
    b=store.record_spot_epoch_fixture(S,obs(2,'900',[trade(1,'loss','-100')]))
    return store,a,b

def mark(a,gap):return {'source':'SYNTHETIC_RESET_FIXTURE','marker_id':'reset-1','prior_epoch_id':a['epochs'][0]['epoch_id'],'discontinuity_receipt_id':gap['last_receipt_id'],'reset_at_utc':(T+timedelta(minutes=3)).isoformat()}

def test_reset_preserves_loss_not_replenishment_gain(tmp_path):
    store,a,b=build(tmp_path)
    assert b['epochs'][0]['net_pnl']=='-100' and b['epochs'][0]['return_pct']=='-10'
    gap=store.record_spot_epoch_fixture(S,obs(4,'1000'))
    assert gap['status']=='continuity_unknown' and gap['uninterrupted_return_pct'] is None
    assert gap['known_fixture_net_pnl']=='-100' and len(gap['epochs'])==1
    reopened=TelemetryStore(store.path); assert reopened.spot_epoch_fixture_review(S)==gap
    c=reopened.record_spot_epoch_fixture(S,obs(5,'1000',marker=mark(a,gap)))
    assert c['status']=='fixture_reset_epoch_started' and len(c['epochs'])==2
    assert c['epochs'][0]['net_pnl']=='-100' and c['epochs'][1]['starting_balance']=='1000'
    assert c['epochs'][1]['net_pnl']=='0' and c['epochs'][1]['return_pct'] is None
    assert c['known_fixture_net_pnl']=='-100' and c['uninterrupted_return_pct'] is None
    assert not c['risk_authorized'] and not c['execution_authorized'] and not c['actual_broker_fill_verified']
    assert reopened.account_options()['account_count']==0 and reopened.closed_trades()==[]


def test_old_duplicate_cannot_affect_new_epoch(tmp_path):
    store,a,b=build(tmp_path);gap=store.record_spot_epoch_fixture(S,obs(4,'1000'))
    c=store.record_spot_epoch_fixture(S,obs(5,'1000',marker=mark(a,gap)))
    # An identical old receipt is idempotent; it cannot restore old epoch.
    assert store.record_spot_epoch_fixture(S,obs(2,'900',[trade(1,'loss','-100')]))==c
    bad=store.record_spot_epoch_fixture(S,obs(6,'900',[trade(6,'loss','-100')]))
    assert bad['status']=='continuity_unknown' and bad['known_fixture_net_pnl']=='-100'
    assert bad['epochs']==c['epochs']


def test_plain_restart_and_recovered_history_same_epoch(tmp_path):
    store,a,b=build(tmp_path);gap=store.record_spot_epoch_fixture(S,obs(3,'900',complete=False))
    assert gap['status']=='continuity_unknown'
    s=TelemetryStore(store.path);r=s.record_spot_epoch_fixture(S,obs(4,'900',[trade(1,'loss','-100')]))
    assert r['status']=='fixture_continuity_reconciled' and r['epochs']==b['epochs']
    assert r['uninterrupted_return_pct']=='-10'

@pytest.mark.parametrize('field,value',[('product','usdm_demo'),('mode','live'),('source','MT5_READ_ONLY'),('currency','USD'),('balance','NaN'),('history_complete',1)])
def test_scope_and_numbers_fail_before_persisting(tmp_path,field,value):
    s=TelemetryStore(tmp_path/'telemetry.sqlite3');o=obs(0,'1000');o[field]=value
    with pytest.raises(ValueError): s.record_spot_epoch_fixture(S,o)
    assert s.spot_epoch_fixture_review(S)['status']=='not_observed'


def test_marker_requires_prior_quarantine_matching_scope_and_time(tmp_path):
    s,a,b=build(tmp_path)
    with pytest.raises(ValueError):s.record_spot_epoch_fixture(S,obs(3,'1000',marker={'source':'SYNTHETIC_RESET_FIXTURE','marker_id':'reset-1','prior_epoch_id':a['epochs'][0]['epoch_id'],'discontinuity_receipt_id':b['last_receipt_id'],'reset_at_utc':(T+timedelta(minutes=2)).isoformat()}))
    gap=s.record_spot_epoch_fixture(S,obs(4,'1000'))
    for change in ({'prior_epoch_id':'wrong'},{'discontinuity_receipt_id':'wrong'},{'reset_at_utc':T.isoformat()},{'source':'provider_announcement'}):
        with pytest.raises(ValueError):s.record_spot_epoch_fixture(S,obs(5,'1000',marker=mark(a,gap)|change))
    assert s.spot_epoch_fixture_review(S)==gap


def test_tamper_and_conflicting_timestamp_rejected(tmp_path):
    s,a,b=build(tmp_path)
    with pytest.raises(ValueError):s.record_spot_epoch_fixture(S,obs(2,'901',[trade(1,'loss','-99')]))
    with sqlite3.connect(s.path) as db:
        raw=json.loads(db.execute("SELECT raw_json FROM operational_events ORDER BY id DESC LIMIT 1").fetchone()[0]);raw['observation']['balance']='1000';db.execute("UPDATE operational_events SET raw_json=? WHERE id=(SELECT MAX(id) FROM operational_events)",(json.dumps(raw),))
    with pytest.raises(ValueError,match='integrity'):s.spot_epoch_fixture_review(S)


def test_fixture_scopes_isolated(tmp_path):
    store,a,b=build(tmp_path);other=store.record_spot_epoch_fixture('case-b',obs(0,'500'))
    assert other['epochs'][0]['epoch_id']!=a['epochs'][0]['epoch_id'] and other['known_fixture_net_pnl']=='0'
    assert store.spot_epoch_fixture_review(S)==b


def test_missing_middle_event_detected_by_chain(tmp_path):
    s,a,b=build(tmp_path);s.record_spot_epoch_fixture(S,obs(4,'1000'))
    with sqlite3.connect(s.path) as db:
        db.execute('DELETE FROM operational_events WHERE event_key=?',(b['last_receipt_id'],))
    with pytest.raises(ValueError,match='integrity'):s.spot_epoch_fixture_review(S)


def test_unexplained_balance_not_a_gain_when_history_unchanged(tmp_path):
    s,a,b=build(tmp_path);gap=s.record_spot_epoch_fixture(S,obs(4,'1000',[trade(1,'loss','-100')]))
    assert gap['status']=='continuity_unknown' and gap['known_fixture_net_pnl']=='-100'
    assert gap['uninterrupted_return_pct'] is None and not gap['current_epoch_fixture_reconciled']


def test_concurrent_conflicting_observation_one_writer(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    s=TelemetryStore(tmp_path/'telemetry.sqlite3');s.record_spot_epoch_fixture(S,obs(0,'1000'))
    def record(args):
        try:return TelemetryStore(s.path).record_spot_epoch_fixture(S,obs(2,args[0],[trade(1,args[1],args[2])]))['status']
        except ValueError:return 'rejected'
    with ThreadPoolExecutor(max_workers=2) as pool:
        results=list(pool.map(record,[('900','loss','-100'),('950','other','-50')]))
    assert sorted(results)==['fixture_continuity_reconciled','rejected']


def test_backup_restore_existing_schema_preserves_fixture_chain(tmp_path):
    from test_state_recovery import m
    from ict_smc_quant.demo_ledger import DemoLedger
    from ict_smc_quant.task_manager import TaskManager
    source=tmp_path/'source';source.mkdir();store,a,b=build(source)
    DemoLedger(store.path);TaskManager(source/'diagnostics.sqlite3').close()
    gap=store.record_spot_epoch_fixture(S,obs(4,'1000'));c=store.record_spot_epoch_fixture(S,obs(5,'1000',marker=mark(a,gap)))
    backup=tmp_path/'backup';stage=tmp_path/'stage';manifest=m.backup(source,backup,offline_confirmed=True)
    assert manifest['databases']['telemetry.sqlite3']['table_counts']['operational_events']==4
    assert m.restore(backup,stage)['status']=='staged_only'
    r=TelemetryStore(stage/'telemetry.sqlite3');assert r.spot_epoch_fixture_review(S)==c and r.closed_trades()==[]
