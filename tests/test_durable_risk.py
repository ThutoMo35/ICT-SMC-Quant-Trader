from dataclasses import replace
from datetime import datetime,timedelta,timezone
from concurrent.futures import ThreadPoolExecutor
import pytest

from ict_smc_quant.durable_risk import DurableFixtureRiskBook, MAX_LIMITS
from ict_smc_quant.risk_boundary import Snapshot, Proposal

NOW=datetime(2026,12,28,17,tzinfo=timezone.utc)
ACCOUNT="fixture-account"
SERIES=("MT5-DEMO-FIXTURE","EURUSD.a")


def setup(path,account=ACCOUNT):
    d=DurableFixtureRiskBook(path)
    s=Snapshot(account,NOW,10000,10000,10000,0,0,10000,True,False)
    d.seed(s,MAX_LIMITS)
    return d


def proposal(q=10,account=ACCOUNT):
    return Proposal(account,"buy",100,99,q,1,1,1,20)


def life(d,intent,seq,state,*,vol=None,evidence=None,sec=None,account=ACCOUNT):
    params=evidence or {}
    if vol is not None:params={"requested_volume":vol}
    return d.fixture_event(account,intent,f"{intent}-{seq}",state,expected_seq=seq,
                           observed_at=NOW+timedelta(seconds=seq if sec is None else sec),evidence=params)


def reserve(d,intent,q=10,sec=1,key=None):
    life(d,intent,0,"prepared",vol=q)
    return d.reserve(key or f"risk-{intent}",intent,proposal(q),series=SERIES,now=NOW+timedelta(seconds=sec))


def through_accept(d,intent):
    for seq,state in enumerate(("checking","check_passed","submission_started","broker_accepted"),1):
        life(d,intent,seq,state)


def test_concurrent_reserved_limit_survives_restart(tmp_path):
    path=tmp_path/"risk.db";d=setup(path)
    for i in range(8):life(d,f"i{i}",0,"prepared",vol=30)
    def request(i):
        worker=DurableFixtureRiskBook(path)
        return worker.reserve(f"r{i}",f"i{i}",proposal(30),series=SERIES,now=NOW+timedelta(seconds=1))
    with ThreadPoolExecutor(max_workers=8) as pool:
        results=list(pool.map(request,range(8)))
    assert sum(r["status"]=="applied" for r in results)==3
    snap=DurableFixtureRiskBook(path).status_fixture(ACCOUNT)
    assert snap["snapshot"]["gross_notional"]==9000
    assert snap["snapshot"]["reserved_loss"]==93
    assert not snap["broker_execution_authorized"]
    assert len(snap["intents"])==3


def test_idempotent_retry_and_conflicting_order(tmp_path):
    path=tmp_path/"risk.db";d=setup(path)
    r=reserve(d,"i")
    assert r["status"]=="applied"
    d=DurableFixtureRiskBook(path)
    assert d.reserve("risk-i","i",proposal(),series=SERIES,now=NOW+timedelta(seconds=2))==r
    with pytest.raises(ValueError,match="conflicting"):
        d.reserve("risk-i","i",proposal(11),series=SERIES,now=NOW+timedelta(seconds=2))
    assert d.reserve("retry","i",proposal(),series=SERIES,now=NOW+timedelta(seconds=2))["reasons"]==["duplicate_order"]
    assert d.status_fixture(ACCOUNT)["snapshot"]["reserved_loss"]==11


def test_unknown_submission_retains_reservation_and_blocks_other_intents(tmp_path):
    path=tmp_path/"risk.db";d=setup(path); reserve(d,"i")
    for seq,state in enumerate(("checking","check_passed","submission_started","submission_unknown"),1):life(d,"i",seq,state)
    d=DurableFixtureRiskBook(path)
    assert d.reconcile_fixture(ACCOUNT,"observe","i",NOW+timedelta(seconds=5))["status"]=="hold_retained"
    assert d.status_fixture(ACCOUNT)["snapshot"]["reserved_loss"]==11
    assert reserve(d,"j",sec=5)["reasons"]==["unresolved_lifecycle"]
    life(d,"i",5,"cancelled",evidence={"reconciled_receipt":"fixture-clear"})
    assert d.reconcile_fixture(ACCOUNT,"clear","i",NOW+timedelta(seconds=6))["status"]=="applied"
    assert d.status_fixture(ACCOUNT)["snapshot"]["reserved_loss"]==0
    assert d.reconcile_fixture(ACCOUNT,"clear","i",NOW+timedelta(seconds=7))["status"]=="applied"


def test_partial_fill_and_close_retain_hold_then_loss_ceiling_persists(tmp_path):
    path=tmp_path/"risk.db";d=setup(path);reserve(d,"i");through_accept(d,"i")
    life(d,"i",5,"partially_filled",evidence={"deal_ticket":"11","volume":4,"price":100,"cost":.1})
    assert d.reconcile_fixture(ACCOUNT,"partial","i",NOW+timedelta(seconds=5))["status"]=="hold_retained"
    assert d.status_fixture(ACCOUNT)["snapshot"]["reserved_loss"]==11
    life(d,"i",6,"filled",evidence={"deal_ticket":"12","volume":6,"price":100,"cost":.1})
    assert d.reconcile_fixture(ACCOUNT,"fill","i",NOW+timedelta(seconds=6))["status"]=="applied"
    life(d,"i",7,"partially_closed",evidence={"deal_ticket":"13","volume":4,"price":99,"cost":.1})
    assert d.reconcile_fixture(ACCOUNT,"partclose","i",NOW+timedelta(seconds=7))["status"]=="hold_retained"
    life(d,"i",8,"closed",evidence={"deal_ticket":"14","volume":6,"price":99,"cost":.1})
    closure=d.reconcile_fixture(ACCOUNT,"settle","i",NOW+timedelta(seconds=8))
    assert closure["status"]=="applied" and closure["result"]==pytest.approx(-10.4)
    d=DurableFixtureRiskBook(path)
    assert d.status_fixture(ACCOUNT)["snapshot"]["equity"]==pytest.approx(9989.6)
    assert d.status_fixture(ACCOUNT)["snapshot"]["reserved_loss"]==0
    assert reserve(d,"increase",q=11,sec=9)["reasons"]==["post_loss_size_increase"]
    assert reserve(d,"same",q=10,sec=10)["status"]=="applied"
    assert d.reconcile_fixture(ACCOUNT,"settle","i",NOW+timedelta(seconds=11))==closure


def test_adverse_fill_failure_latches_halt_and_retains_reservation(tmp_path):
    path=tmp_path/"risk.db";d=setup(path);reserve(d,"i");through_accept(d,"i")
    life(d,"i",5,"filled",evidence={"deal_ticket":"10","volume":10,"price":120,"cost":1})
    r=d.reconcile_fixture(ACCOUNT,"badfill","i",NOW+timedelta(seconds=5))
    assert r["status"]=="denied" and r["hold_retained"] and r["halted"]
    s=DurableFixtureRiskBook(path).status_fixture(ACCOUNT)
    assert s["snapshot"]["kill_switch"] and s["snapshot"]["reserved_loss"]==11


def test_risk_baseline_never_reset_or_cross_day_without_evidence(tmp_path):
    path=tmp_path/"risk.db";d=setup(path)
    with pytest.raises(ValueError,match="already exists"):
        s=Snapshot(ACCOUNT,NOW,10000,10000,10000,0,0,10000,True,False)
        d.seed(s,MAX_LIMITS,event_id="newseed")
    assert reserve(d,"stale",sec=31)["reasons"]==["stale_snapshot"]
    life(d,"tomorrow",0,"prepared",vol=10,sec=86400)
    assert d.reserve("tomorrow","tomorrow",proposal(),series=SERIES,now=NOW+timedelta(days=1))["reasons"]==["day_baseline_unverified"]


def test_refresh_mismatch_persists_halt(tmp_path):
    path=tmp_path/"risk.db";d=setup(path)
    s=Snapshot(ACCOUNT,NOW+timedelta(seconds=10),20000,10000,10000,0,0,10000,True,False)
    result=d.refresh(ACCOUNT,"bad",s,NOW+timedelta(seconds=10))
    assert result["status"]=="denied" and result["halted"]
    d=DurableFixtureRiskBook(path)
    assert d.status_fixture(ACCOUNT)["snapshot"]["kill_switch"]
    assert reserve(d,"later",sec=11)["reasons"]==["unhealthy_or_killed"]


def test_real_account_and_loosened_limits_rejected(tmp_path):
    d=DurableFixtureRiskBook(tmp_path/"db")
    with pytest.raises(PermissionError):
        d.seed(Snapshot("acct-real",NOW,10000,10000,10000,0,0,10000,True,False),MAX_LIMITS)
    with pytest.raises(ValueError,match="hard policy"):
        d.seed(Snapshot(ACCOUNT,NOW,10000,10000,10000,0,0,10000,True,False),
               replace(MAX_LIMITS,trade_fraction=.01))

def test_valid_fixture_freshness_renewal_survives_restart_without_resetting_risk(tmp_path):
    path=tmp_path/"risk.db";d=setup(path);reserve(d,"i")
    current=d.status_fixture(ACCOUNT)["snapshot"]
    observed=Snapshot(**{**current,"observed_at":NOW+timedelta(seconds=15)})
    d.refresh(ACCOUNT,"valid observation",observed,NOW+timedelta(seconds=15))
    d=DurableFixtureRiskBook(path)
    s=d.status_fixture(ACCOUNT)["snapshot"]
    assert s["reserved_loss"]==11 and s["gross_notional"]==1000
    assert reserve(d,"j",sec=20)["status"]=="applied"


def test_accounts_do_not_share_risk_or_idempotency(tmp_path):
    path=tmp_path/"risk.db";d=setup(path);setup(path,"fixture-other")
    reserve(d,"i")
    assert d.status_fixture("fixture-other")["snapshot"]["reserved_loss"]==0
    life(d,"i-other",0,"prepared",vol=10,account="fixture-other")
    result=d.reserve("risk-i","i-other",proposal(account="fixture-other"),
                     series=SERIES,now=NOW+timedelta(seconds=1))
    assert result["status"]=="applied"
    assert d.status_fixture(ACCOUNT)["snapshot"]["reserved_loss"]==11
    assert d.status_fixture("fixture-other")["snapshot"]["reserved_loss"]==11
