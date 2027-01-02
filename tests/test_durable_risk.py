from dataclasses import replace
from datetime import datetime,timedelta,timezone
from concurrent.futures import ThreadPoolExecutor
import json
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


@pytest.mark.parametrize("state", ["broker_accepted", "partially_filled", "filled", "closed"])
def test_unbooked_exposure_blocks_new_risk_after_restart(tmp_path, state):
    path = tmp_path / "risk.db"
    d = setup(path)
    # Lifecycle receipts can arrive independently of the reservation journal.
    life(d, "orphan", 0, "prepared", vol=100)
    through_accept(d, "orphan")
    if state != "broker_accepted":
        partial = state == "partially_filled"
        life(d, "orphan", 5, "partially_filled" if partial else "filled",
             evidence={"deal_ticket":"11", "volume":50 if partial else 100, "price":100, "cost":0})
    if state == "closed":
        life(d, "orphan", 6, "closed", evidence={"deal_ticket":"12", "volume":100, "price":99, "cost":1})

    d = DurableFixtureRiskBook(path)
    before = d.status_fixture(ACCOUNT)
    denied = reserve(d, "next", sec=7)
    assert denied["status"] == "denied" and denied["reasons"] == ["unresolved_lifecycle"]
    assert not denied["broker_execution_authorized"]
    d = DurableFixtureRiskBook(path)
    assert d.reserve("risk-next", "next", proposal(), series=SERIES, now=NOW+timedelta(seconds=8)) == denied
    after = d.status_fixture(ACCOUNT)
    assert after["snapshot"] == before["snapshot"] and after["intents"] == {}
    assert after["journal_events"] == before["journal_events"] + 1


def test_unbooked_unknown_requires_observed_clearance_only_on_its_account(tmp_path):
    path = tmp_path / "risk.db"
    d = setup(path)
    other = "fixture-other"
    setup(path, other)
    life(d, "orphan", 0, "prepared", vol=10)
    for seq, state in enumerate(("checking", "check_passed", "submission_started", "submission_unknown"), 1):
        life(d, "orphan", seq, state)
    life(d, "independent", 0, "prepared", vol=10, account=other)
    assert d.reserve("other", "independent", proposal(account=other), series=SERIES,
                     now=NOW+timedelta(seconds=5))["status"] == "applied"
    denied = reserve(d, "next", sec=5)
    assert denied["status"] == "denied" and denied["reasons"] == ["unresolved_lifecycle"]
    life(d, "orphan", 5, "cancelled", sec=10, evidence={"reconciled_receipt":"fixture-clear"})
    due = NOW + timedelta(seconds=10)
    early = d.reserve("early", "next", proposal(), series=SERIES, now=due-timedelta(microseconds=1))
    assert early["reasons"] == ["unresolved_lifecycle"]
    assert d.reserve("clear", "next", proposal(), series=SERIES, now=due)["status"] == "applied"


def test_future_unbooked_intent_cannot_change_an_earlier_reservation(tmp_path):
    d = setup(tmp_path / "risk.db")
    life(d, "later", 0, "prepared", vol=10, sec=5)
    life(d, "later", 1, "checking", sec=6)
    life(d, "later", 2, "check_unknown", sec=7)
    assert reserve(d, "first", sec=1)["status"] == "applied"
    assert reserve(d, "second", sec=5)["status"] == "applied"
    assert reserve(d, "third", sec=7)["reasons"] == ["unresolved_lifecycle"]


def test_unbooked_exposure_does_not_prevent_reconciling_a_booked_loss(tmp_path):
    d = setup(tmp_path / "risk.db")
    assert reserve(d, "held")["status"] == "applied"
    through_accept(d, "held")
    life(d, "held", 5, "filled", evidence={"deal_ticket":"11", "volume":10, "price":100, "cost":0})
    assert d.reconcile_fixture(ACCOUNT, "fill", "held", NOW+timedelta(seconds=5))["status"] == "applied"
    life(d, "orphan", 0, "prepared", vol=10)
    through_accept(d, "orphan")
    assert reserve(d, "next", sec=6)["status"] == "denied"
    life(d, "held", 6, "closed", evidence={"deal_ticket":"12", "volume":10, "price":99, "cost":1}, sec=7)
    assert d.reconcile_fixture(ACCOUNT, "settle", "held", NOW+timedelta(seconds=7))["result"] == -11
    life(d, "orphan", 5, "cancelled", sec=8)
    assert reserve(d, "larger", q=11, sec=9)["reasons"] == ["post_loss_size_increase"]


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


def test_entry_fees_across_partial_deals_cannot_breach_trade_limit(tmp_path):
    path = tmp_path / "risk.db"
    d = setup(path)
    assert reserve(d, "i", 49)["status"] == "applied"
    through_accept(d, "i")
    for seq, state, qty in [(5, "partially_filled", 20), (6, "filled", 29)]:
        life(d, "i", seq, state, evidence={"deal_ticket": seq, "volume": qty, "price": 100, "cost": 1})
    due = NOW + timedelta(seconds=6)
    early = d.reconcile_fixture(ACCOUNT, "fill", "i", due - timedelta(microseconds=1))
    assert early["status"] == "hold_retained"
    assert not d.status_fixture(ACCOUNT)["snapshot"]["kill_switch"]

    # Stop risk 49 plus two observed fees exceeds the 50 cap.
    result = d.reconcile_fixture(ACCOUNT, "fill", "i", due)
    assert result["status"] == "denied" and result["reasons"] == ["trade_risk"]
    assert result["hold_retained"] and result["halted"]
    restarted = DurableFixtureRiskBook(path)
    assert restarted.reconcile_fixture(ACCOUNT, "fill", "i", due) == result
    status = restarted.status_fixture(ACCOUNT)
    assert status["snapshot"]["kill_switch"] and status["snapshot"]["reserved_loss"] == 50
    assert status["intents"] == {"i": "reserved"} and status["journal_events"] == 3
    assert reserve(restarted, "next", sec=7)["status"] == "denied"


def test_entry_fee_cannot_consume_unavailable_margin(tmp_path):
    d = setup(tmp_path / "risk.db")
    life(d, "i", 0, "prepared", vol=10)
    p = replace(proposal(), required_margin=10000)
    assert d.reserve("hold", "i", p, series=SERIES, now=NOW)["status"] == "applied"
    through_accept(d, "i")
    life(d, "i", 5, "filled", evidence={"deal_ticket": 1, "volume": 10, "price": 100, "cost": 1})
    result = d.reconcile_fixture(ACCOUNT, "fill", "i", NOW + timedelta(seconds=5))
    assert result["reasons"] == ["margin"] and result["hold_retained"] and result["halted"]


@pytest.mark.parametrize("fee,hold", [(.25, 11), (1, 11), (3, 13)])
def test_entry_fee_floor_survives_restart_without_double_charge_or_larger_loss_ceiling(tmp_path, fee, hold):
    path = tmp_path / "risk.db"
    d = setup(path)
    reserve(d, "i")
    through_accept(d, "i")
    life(d, "i", 5, "filled", evidence={"deal_ticket": 1, "volume": 10, "price": 100, "cost": fee})
    assert d.reconcile_fixture(ACCOUNT, "fill", "i", NOW + timedelta(seconds=5))["status"] == "applied"
    d = DurableFixtureRiskBook(path)
    snapshot = d.status_fixture(ACCOUNT)["snapshot"]
    assert snapshot["reserved_loss"] == hold and snapshot["equity"] == 10000
    life(d, "next", 0, "prepared", vol=10)
    margin = replace(proposal(), required_margin=9980)
    r = d.reserve("next-hold", "next", margin, series=SERIES, now=NOW + timedelta(seconds=5))
    assert r["status"] == "denied" and r["reasons"] == ["margin"]
    life(d, "i", 6, "closed", evidence={"deal_ticket": 2, "volume": 10, "price": 99, "cost": .5})
    due = NOW + timedelta(seconds=6)
    settled = d.reconcile_fixture(ACCOUNT, "exit", "i", due)
    assert settled["result"] == -10 - fee - .5
    d = DurableFixtureRiskBook(path)
    assert d.reconcile_fixture(ACCOUNT, "exit", "i", due) == settled
    snapshot = d.status_fixture(ACCOUNT)["snapshot"]
    assert snapshot["reserved_loss"] == 0 and snapshot["equity"] == 10000 + settled["result"]
    # The overrun cannot expand the original 11 risk ceiling after a loss.
    life(d, "wider", 0, "prepared", vol=10)
    wider = replace(proposal(), stop=98.9)
    assert d.reserve("retry", "wider", wider, series=SERIES, now=due)["reasons"] == ["post_loss_size_increase"]
    assert reserve(d, "same", sec=7)["status"] == "applied"


@pytest.mark.parametrize("fee,recorded", [(.5, None), (3, None), (3, 1)])
def test_entry_fee_proof_on_legacy_replay_and_cached_fill(tmp_path, fee, recorded):
    path = tmp_path / "risk.db"
    d = setup(path)
    reserve(d, "i")
    through_accept(d, "i")
    life(d, "i", 5, "filled", evidence={"deal_ticket": 1, "volume": 10, "price": 100, "cost": fee})
    due = NOW + timedelta(seconds=5)
    result = d.reconcile_fixture(ACCOUNT, "fill", "i", due)
    # Emulate a legacy price-only request or an inconsistent recorded cost.
    with d._transaction() as db:
        request = json.loads(db.execute("SELECT request FROM fixture_risk_events WHERE event_id='fill'").fetchone()[0])
        request["params"].pop("entry_cost", None)
        if recorded is not None:
            request["params"]["entry_cost"] = recorded
        db.execute("UPDATE fixture_risk_events SET request=? WHERE event_id='fill'", (json.dumps(request),))
    d = DurableFixtureRiskBook(path)
    if fee <= 1:
        assert d.status_fixture(ACCOUNT)["snapshot"]["reserved_loss"] == 11
        assert d.reconcile_fixture(ACCOUNT, "fill", "i", due) == result
        life(d, "next", 0, "prepared", vol=10)
        margin = replace(proposal(), required_margin=9980)
        assert d.reserve("next-hold", "next", margin, series=SERIES, now=due)["reasons"] == ["margin"]
        return
    with pytest.raises(ValueError, match="entry cost"):
        d.status_fixture(ACCOUNT)
    with pytest.raises(ValueError, match="entry cost"):
        d.reconcile_fixture(ACCOUNT, "fill", "i", due)


def test_duplicate_fill_and_exit_cannot_credit_two_orders(tmp_path):
    path = tmp_path/"risk.db"
    d = setup(path)
    for intent in ("a", "b"):
        assert reserve(d, intent)["status"] == "applied"
    for intent in ("a", "b"):
        through_accept(d, intent)
    entry = {"deal_ticket": "9101", "volume": 10, "price": 100, "cost": .5}
    exit_deal = {"deal_ticket": "9102", "volume": 10, "price": 101, "cost": .5}
    life(d, "a", 5, "filled", evidence=entry)
    d.reconcile_fixture(ACCOUNT, "fill-a", "a", NOW + timedelta(seconds=5))
    life(d, "a", 6, "closed", evidence=exit_deal)
    settled = d.reconcile_fixture(ACCOUNT, "close-a", "a", NOW + timedelta(seconds=6))
    assert settled["result"] == 9 and not settled["broker_execution_authorized"]

    d = DurableFixtureRiskBook(path)
    with pytest.raises(ValueError, match="deal already recorded"):
        life(d, "b", 5, "filled", evidence=entry)
    life(d, "b", 5, "filled", evidence=dict(entry, deal_ticket="9103"), sec=7)
    d.reconcile_fixture(ACCOUNT, "fill-b", "b", NOW + timedelta(seconds=7))
    with pytest.raises(ValueError, match="deal already recorded"):
        life(d, "b", 6, "closed", evidence=exit_deal, sec=8)
    assert d.reconcile_fixture(ACCOUNT, "close-b", "b", NOW + timedelta(seconds=8))["status"] == "hold_retained"
    state = DurableFixtureRiskBook(path).status_fixture(ACCOUNT)
    assert state["intents"] == {"a": "settled", "b": "filled"}
    assert state["snapshot"]["equity"] == 10009 and state["snapshot"]["reserved_loss"] == 11
    life(d, "b", 6, "closed", evidence=dict(exit_deal, deal_ticket="9104", price=99), sec=9)
    assert d.reconcile_fixture(ACCOUNT, "close-b", "b", NOW + timedelta(seconds=9))["result"] == -11
    assert d.status_fixture(ACCOUNT)["snapshot"]["equity"] == 9998
    assert reserve(d, "larger", q=11, sec=10)["reasons"] == ["post_loss_size_increase"]


def test_legacy_duplicate_deal_blocks_only_its_account_without_rewriting_history(tmp_path):
    import json
    path = tmp_path/"risk.db"
    d = setup(path)
    other = "fixture-other"
    setup(path, other)
    for intent in ("a", "b"):
        reserve(d, intent)
    for intent, ticket in (("a", "51"), ("b", "52")):
        through_accept(d, intent)
        life(d, intent, 5, "filled", evidence={"deal_ticket": ticket, "volume": 10, "price": 100, "cost": 0})
        d.reconcile_fixture(ACCOUNT, "fill-" + intent, intent, NOW + timedelta(seconds=5))
    # Recreate an older journal with a reused ticket on a different intent.
    with d._transaction() as db:
        raw = db.execute("SELECT body FROM demo_lifecycle_events WHERE event_id='b-5'").fetchone()[0]
        body = json.loads(raw)
        body["evidence"]["deal_ticket"] = 51
        db.execute("UPDATE demo_lifecycle_events SET body=? WHERE event_id='b-5'", (json.dumps(body),))
        original = db.execute("SELECT * FROM demo_lifecycle_events ORDER BY event_id").fetchall()
    d = DurableFixtureRiskBook(path)
    with pytest.raises(ValueError, match="duplicate.*deal"):
        d.status_fixture(ACCOUNT)
    with pytest.raises(ValueError, match="duplicate.*deal"):
        d.reconcile_fixture(ACCOUNT, "fill-b", "b", NOW + timedelta(seconds=6))
    with d._transaction() as db:
        assert db.execute("SELECT * FROM demo_lifecycle_events ORDER BY event_id").fetchall() == original
    for seq, phase in enumerate(("prepared", "checking", "check_passed", "submission_started", "broker_accepted")):
        life(d, "c", seq, phase, account=other, vol=10 if seq == 0 else None)
        if seq == 0:
            assert d.reserve("risk-c", "c", proposal(account=other), series=SERIES, now=NOW)["status"] == "applied"
    life(d, "c", 5, "filled", account=other, evidence={"deal_ticket": "51", "volume": 10, "price": 100, "cost": 0})
    assert d.reconcile_fixture(other, "fill-c", "c", NOW + timedelta(seconds=5))["status"] == "applied"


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


def test_flat_day_rollover_survives_restart_and_is_idempotent(tmp_path):
    path=tmp_path/"risk.db";d=DurableFixtureRiskBook(path)
    d.seed(Snapshot(ACCOUNT,NOW,10000,10000,10000,0,0,10000,True,False),replace(MAX_LIMITS,daily_loss_fraction=.002))
    reserve(d,"loss");through_accept(d,"loss")
    life(d,"loss",5,"filled",evidence={"deal_ticket":"10","volume":10,"price":100,"cost":.5})
    assert d.reconcile_fixture(ACCOUNT,"fill","loss",NOW+timedelta(seconds=5))["status"]=="applied"
    life(d,"loss",6,"closed",evidence={"deal_ticket":"11","volume":10,"price":99,"cost":.5})
    assert d.reconcile_fixture(ACCOUNT,"settle","loss",NOW+timedelta(seconds=6))["result"]==-11
    assert reserve(d,"old-day",sec=7)["reasons"]==["daily_loss"]
    midnight=(NOW+timedelta(days=1)).replace(hour=0)
    life(d,"new-day",0,"prepared",vol=10,sec=25200)
    assert d.reserve("pre-boundary","new-day",proposal(),series=SERIES,now=midnight)["reasons"]==["day_baseline_unverified"]
    state=d.status_fixture(ACCOUNT)
    observed=Snapshot(**{**state["snapshot"],"observed_at":midnight})
    result=d.rollover_day(ACCOUNT,"day-boundary",observed,midnight)
    assert result["status"]=="applied" and result["result"]["daily_start_equity"]==9989
    assert not result["broker_execution_authorized"]
    d=DurableFixtureRiskBook(path)
    assert d.rollover_day(ACCOUNT,"day-boundary",observed,midnight)==result
    new=d.status_fixture(ACCOUNT)
    assert new["risk_day_utc"]==midnight.date().isoformat()
    assert new["snapshot"]["peak_equity"]==10000
    assert new["snapshot"]["daily_start_equity"]==9989
    # The prior loss ceiling carries forward and is not cleared at midnight.
    life(d,"larger",0,"prepared",vol=11,sec=25200)
    assert d.reserve("larger","larger",proposal(11),series=SERIES,now=midnight)["reasons"]==["post_loss_size_increase"]
    assert d.reserve("allowed","new-day",proposal(),series=SERIES,now=midnight)["status"]=="applied"
    assert d.status_fixture(ACCOUNT)["intents"]["loss"]=="settled"


@pytest.mark.parametrize("kind",["pending","halted","misstated","late","skipped"])
def test_durable_day_rollover_cannot_erase_risk_or_guess_boundary(tmp_path,kind):
    path=tmp_path/"risk.db";d=setup(path)
    if kind=="pending": reserve(d,"i")
    if kind=="halted": d.halt(ACCOUNT,"halt",NOW+timedelta(seconds=1))
    now=(NOW+timedelta(days=1)).replace(hour=0)
    if kind=="late": now+=timedelta(seconds=1)
    if kind=="skipped": now+=timedelta(days=1)
    before=d.status_fixture(ACCOUNT)
    observed=Snapshot(**{**before["snapshot"],"observed_at":now})
    if kind=="misstated": observed=replace(observed,equity=20000,free_margin=20000)
    failed=d.rollover_day(ACCOUNT,"bad-boundary",observed,now)
    assert failed["status"]=="denied" and not failed["broker_execution_authorized"]
    d=DurableFixtureRiskBook(path);after=d.status_fixture(ACCOUNT)
    assert after["snapshot"]==before["snapshot"] and after["risk_day_utc"]==before["risk_day_utc"]
    assert after["intents"]==before["intents"]
    assert d.rollover_day(ACCOUNT,"bad-boundary",observed,now)==failed


def test_boundary_rejects_orphan_fixture_fill_even_with_flat_cash_projection(tmp_path):
    d=setup(tmp_path/"risk.db")
    # A fixture lifecycle can be independently recorded; never interpret a
    # flat risk projection as a reconciled account if orphan exposure exists.
    life(d,"orphan",0,"prepared",vol=10)
    through_accept(d,"orphan")
    life(d,"orphan",5,"filled",evidence={"deal_ticket":"100","volume":10,"price":100,"cost":0})
    midnight=(NOW+timedelta(days=1)).replace(hour=0)
    before=d.status_fixture(ACCOUNT)
    observed=Snapshot(**{**before["snapshot"],"observed_at":midnight})
    assert d.rollover_day(ACCOUNT,"uncertain",observed,midnight)["reasons"]==["unresolved_boundary_lifecycle"]
    assert d.status_fixture(ACCOUNT)["snapshot"]==before["snapshot"]


def test_no_rollover_real_account_invalid_snapshot_or_cross_account(tmp_path):
    d=setup(tmp_path/"risk.db")
    midnight=(NOW+timedelta(days=1)).replace(hour=0)
    before=d.status_fixture(ACCOUNT)
    observed=Snapshot(**{**before["snapshot"],"observed_at":midnight})
    with pytest.raises(PermissionError):
        d.rollover_day("acct-real","bad",replace(observed,account="acct-real"),midnight)
    with pytest.raises(ValueError):
        d.rollover_day(ACCOUNT,"bad",replace(observed,account="fixture-other"),midnight)
    with pytest.raises(ValueError):
        d.rollover_day(ACCOUNT,"bad",replace(observed,equity=float("nan")),midnight)
    with pytest.raises(ValueError):
        d.rollover_day(ACCOUNT,"bad",replace(observed,reserved_loss=False),midnight)
    assert d.status_fixture(ACCOUNT)==before


def test_future_cancellation_cannot_release_an_unknown_submission(tmp_path):
    path = tmp_path/"risk.db"
    d = setup(path)
    reserve(d, "i")
    for seq, state in enumerate(("checking", "check_passed", "submission_started", "submission_unknown"), 1):
        life(d, "i", seq, state)
    life(d, "i", 5, "cancelled", sec=12, evidence={"reconciled_receipt": "fixture-clear"})
    due = NOW + timedelta(seconds=12)
    early = due - timedelta(microseconds=1)
    before = d.status_fixture(ACCOUNT)
    result = d.reconcile_fixture(ACCOUNT, "clear", "i", early)
    assert result["status"] == "hold_retained" and not result["broker_execution_authorized"]
    d = DurableFixtureRiskBook(path)
    assert d.status_fixture(ACCOUNT) == before
    assert before["snapshot"]["reserved_loss"] == 11 and before["snapshot"]["free_margin"] == 9980
    assert reserve(d, "other", sec=11)["reasons"] == ["unresolved_lifecycle"]
    release = d.reconcile_fixture(ACCOUNT, "clear", "i", due)
    assert release["status"] == "applied" and not release["broker_execution_authorized"]
    assert d.status_fixture(ACCOUNT)["snapshot"]["reserved_loss"] == 0
    assert d.reconcile_fixture(ACCOUNT, "clear", "i", due) == release


def test_preloaded_deals_only_reconcile_through_the_observed_instant(tmp_path):
    path = tmp_path/"risk.db"
    d = setup(path)
    reserve(d, "i")
    through_accept(d, "i")
    life(d, "i", 5, "partially_filled", evidence={"deal_ticket":"1", "volume":4, "price":100, "cost":.1})
    life(d, "i", 6, "filled", evidence={"deal_ticket":"2", "volume":6, "price":100, "cost":.1})
    life(d, "i", 7, "partially_closed", evidence={"deal_ticket":"3", "volume":4, "price":99, "cost":.1})
    life(d, "i", 8, "closed", evidence={"deal_ticket":"4", "volume":6, "price":99, "cost":.1})
    for action, second, phase in (("fill", 6, "reserved"), ("settle", 8, "filled")):
        due = NOW + timedelta(seconds=second)
        before = d.status_fixture(ACCOUNT)
        assert before["intents"] == {"i": phase}
        assert before["snapshot"]["equity"] == 10000 and before["snapshot"]["reserved_loss"] == 11
        early = d.reconcile_fixture(ACCOUNT, action, "i", due - timedelta(microseconds=1))
        assert early["status"] == "hold_retained" and not early["broker_execution_authorized"]
        d = DurableFixtureRiskBook(path)
        assert d.status_fixture(ACCOUNT) == before
        result = d.reconcile_fixture(ACCOUNT, action, "i", due)
        assert result["status"] == "applied" and not result["broker_execution_authorized"]
    assert result["result"] == pytest.approx(-10.4)
    assert d.status_fixture(ACCOUNT)["snapshot"]["equity"] == pytest.approx(9989.6)
    assert reserve(d, "larger", q=11, sec=9)["reasons"] == ["post_loss_size_increase"]


def test_future_preparation_cannot_support_a_reservation(tmp_path):
    d = setup(tmp_path/"risk.db")
    life(d, "i", 0, "prepared", vol=10, sec=3)
    due = NOW + timedelta(seconds=3)
    result = d.reserve("early", "i", proposal(), series=SERIES, now=due - timedelta(microseconds=1))
    assert result["status"] == "denied" and not result["broker_execution_authorized"]
    assert d.status_fixture(ACCOUNT)["intents"] == {}
    assert d.reserve("on-time", "i", proposal(), series=SERIES, now=due)["status"] == "applied"


def test_future_acceptance_cannot_clear_another_intents_unknown_state(tmp_path):
    d = setup(tmp_path/"risk.db")
    reserve(d, "i")
    for seq, state in enumerate(("checking", "check_passed", "submission_started", "submission_unknown"), 1):
        life(d, "i", seq, state)
    life(d, "i", 5, "broker_accepted", sec=10, evidence={"reconciled_receipt": "fixture-accepted"})
    assert reserve(d, "j", sec=9)["reasons"] == ["unresolved_lifecycle"]
    assert d.status_fixture(ACCOUNT)["intents"] == {"i": "reserved"}
    assert d.reserve("retry", "j", proposal(), series=SERIES, now=NOW + timedelta(seconds=10))["status"] == "applied"


@pytest.mark.parametrize("action", ["reserve", "release"])
def test_backdated_retry_cannot_read_a_future_risk_result(tmp_path, action):
    path = tmp_path/"risk.db"
    d = setup(path)
    reserve(d, "i")
    through_accept(d, "i")
    life(d, "i", 5, "cancelled")
    d.reconcile_fixture(ACCOUNT, "clear", "i", NOW + timedelta(seconds=5))
    d = DurableFixtureRiskBook(path)
    before = d.status_fixture(ACCOUNT)
    with pytest.raises(ValueError, match="clock regressed"):
        if action == "reserve":
            d.reserve("risk-i", "i", proposal(), series=SERIES, now=NOW)
        else:
            d.reconcile_fixture(ACCOUNT, "clear", "i", NOW + timedelta(seconds=4))
    assert d.status_fixture(ACCOUNT) == before


@pytest.mark.parametrize("action", ["reserve", "release", "fill", "settle"])
def test_restart_refuses_historical_transition_that_predates_its_proof(tmp_path, action):
    path = tmp_path/"risk.db"
    d = setup(path)
    life(d, "i", 0, "prepared", vol=10, sec=1)
    d.reserve("reserve", "i", proposal(), series=SERIES, now=NOW + timedelta(seconds=1))
    if action != "reserve":
        through_accept(d, "i")
        if action == "release":
            life(d, "i", 5, "cancelled")
            d.reconcile_fixture(ACCOUNT, "release", "i", NOW + timedelta(seconds=5))
        else:
            life(d, "i", 5, "filled", evidence={"deal_ticket":"1", "volume":10, "price":100, "cost":0})
            d.reconcile_fixture(ACCOUNT, "fill", "i", NOW + timedelta(seconds=5))
            if action == "settle":
                life(d, "i", 6, "closed", evidence={"deal_ticket":"2", "volume":10, "price":101, "cost":0})
                d.reconcile_fixture(ACCOUNT, "settle", "i", NOW + timedelta(seconds=6))
    # Recreate a pre-fix journal with an otherwise valid, premature decision.
    stamp = NOW + timedelta(seconds={"reserve":0, "release":4, "fill":4, "settle":5}[action])
    with d._transaction() as db:
        db.execute("UPDATE fixture_risk_events SET observed_at=? WHERE event_id=?",
                   (stamp.isoformat(timespec="microseconds"), action))
    d = DurableFixtureRiskBook(path)
    with pytest.raises(ValueError, match="lifecycle evidence"):
        d.status_fixture(ACCOUNT)
    with pytest.raises(ValueError, match="lifecycle evidence"):
        reserve(d, "j", sec=6)
