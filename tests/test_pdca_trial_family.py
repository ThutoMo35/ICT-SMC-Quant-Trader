from datetime import datetime,timezone,timedelta
import sqlite3
import pytest
from ict_smc_quant import pdca,trial_family
from ict_smc_quant.paper_attribution import digest
from ict_smc_quant.telemetry import TelemetryStore
from test_pdca_plan_do import plan_fixture
from test_pdca_check import run_trade
from test_self_improvement import pipeline
from test_unified_runtime import T,STEP


def fixture(tmp_path):
    window=dict(decision_end=T+timedelta(days=2),settle_by=T+timedelta(days=2)+STEP,minimum_closed=1)
    base=plan_fixture(tmp_path/"base",**window)
    a=plan_fixture(tmp_path/"a",baseline_ref=base["plan_id"][len(pdca.PREFIX):],**window)
    b=plan_fixture(tmp_path/"b",baseline_ref=base["plan_id"][len(pdca.PREFIX):],minimum_expectancy_bps=2.,**window)
    store=TelemetryStore(tmp_path/"ledger.sqlite")
    for p in (base,a,b):store.register_pdca_plan(p)
    family=trial_family.make_plan(trials={"a":a["plan_id"][len(pdca.PREFIX):],"b":b["plan_id"][len(pdca.PREFIX):]},
        baseline_id="fixed",baseline_config_sha256=base["plan_id"][len(pdca.PREFIX):],
        days=[T.date().isoformat(),(T+timedelta(days=1)).date().isoformat(),(T+timedelta(days=2)).date().isoformat()],
        source_sha256=digest("development source"),split_sha256=digest("frozen split"),cost_sha256=digest("cost"),
        registered_at=datetime.now(timezone.utc),scope="PDCA local simulation declared candidate family")
    return store,base,a,b,family


def now():return datetime.now(timezone.utc)

def test_frozen_family_persists_and_check_act_detect_other_member_change(tmp_path):
    store,base,a,b,family=fixture(tmp_path)
    assert store.register_pdca_trial_family(family)
    assert not store.register_pdca_trial_family(family)
    for p in (base,a):run_trade(store,p)
    reopened=TelemetryStore(store.path)
    check=reopened.check_pdca_plan(a["plan_id"],as_of=now())
    c=check["family_context"]
    assert c["registered_trial_count"]==2 and c["members"]["b"]["status"]=="no_attempt_evidence"
    assert c["status"]=="incomplete_family" and c["statistical_qualification"]=="unverified"
    assert check["status"]=="descriptive_threshold_not_met" and not check["promotion_authorized"]
    act=pipeline().observe_pdca_check(reopened,a["plan_id"],check["check_id"],actor="test")
    assert act["action"]=="recover_trial_family_evidence" and act["family_id"]==family["plan_id"]
    assert not act["execution_authorized"]
    run_trade(reopened,b)
    with pytest.raises(ValueError,match="stale"):pipeline().observe_pdca_check(reopened,a["plan_id"],check["check_id"],actor="test")
    newer=reopened.check_pdca_plan(a["plan_id"],as_of=now())
    assert newer["family_context"]["status"]=="all_member_checks_descriptive"
    assert newer["family_context"]["statistical_qualification"]=="unverified"
    assert pipeline().observe_pdca_check(reopened,a["plan_id"],newer["check_id"],actor="test")["action"]=="investigate_underperformance"
    assert len(reopened.pdca_actions(a["plan_id"]))==2

def test_registration_after_evidence_rejected(tmp_path):
    store,base,a,b,family=fixture(tmp_path)
    run_trade(store,a)
    with pytest.raises(ValueError,match="before"):store.register_pdca_trial_family(family)

def test_registration_incompatible_or_duplicate_member_rejected(tmp_path):
    store,base,a,b,family=fixture(tmp_path)
    def altered(**changes):
        body={k:v for k,v in family.items() if k!="plan_id"};body.update(changes);return dict(body,plan_id=digest(body))
    with pytest.raises(ValueError):store.register_pdca_trial_family(altered(trials={"a":family["trials"]["a"],"duplicate":family["trials"]["a"]}))
    with pytest.raises(ValueError):store.register_pdca_trial_family(altered(trials={"a":family["trials"]["a"],"unknown":"f"*64}))
    assert store.register_pdca_trial_family(family)
    with pytest.raises(ValueError,match="already bound"):store.register_pdca_trial_family(altered(scope="different family"))

def test_tampered_membership_fails_closed(tmp_path):
    store,base,a,b,family=fixture(tmp_path)
    store.register_pdca_trial_family(family)
    with sqlite3.connect(store.path) as db:db.execute("DELETE FROM pdca_trial_members WHERE pdca_plan_id=?",(b["plan_id"],))
    with pytest.raises(ValueError,match="membership"):store.check_pdca_plan(a["plan_id"],as_of=now())

def test_legacy_check_and_act_unchanged_without_family(tmp_path):
    store,base,a,b,family=fixture(tmp_path)
    c=store.check_pdca_plan(a["plan_id"],as_of=now())
    assert c["schema"]=="pdca-check-v1" and "family_context" not in c
    act=pipeline().observe_pdca_check(store,a["plan_id"],c["check_id"],actor="test")
    assert act["schema"]=="pdca-act-v1" and act["action"]=="recover_evidence"


def test_old_member_cannot_be_backdated_or_orphaned(tmp_path):
    store,base,a,b,family=fixture(tmp_path)
    store.register_pdca_trial_family(family)
    with pytest.raises(ValueError,match="predates"):store.check_pdca_plan(a["plan_id"],as_of=T+timedelta(days=3))
    with pytest.raises(ValueError,match="baseline"):store.check_pdca_plan(base["plan_id"],as_of=now())
    with sqlite3.connect(store.path) as db:db.execute("DELETE FROM pdca_trial_members WHERE pdca_plan_id=?",(a["plan_id"],))
    with pytest.raises(ValueError,match="membership"):store.check_pdca_plan(a["plan_id"],as_of=now())


def test_family_registry_and_action_survive_recovery(tmp_path):
    from test_state_recovery import m
    from ict_smc_quant.demo_ledger import DemoLedger
    from ict_smc_quant.task_manager import TaskManager
    from ict_smc_quant.durable_risk import DurableFixtureRiskBook
    store,base,a,b,family=fixture(tmp_path/"research")
    store.register_pdca_trial_family(family)
    for p in (base,a):run_trade(store,p)
    check=store.check_pdca_plan(a["plan_id"],as_of=now())
    act=pipeline().observe_pdca_check(store,a["plan_id"],check["check_id"],actor="test")
    source=tmp_path/"source";source.mkdir()
    path=source/"telemetry.sqlite3"
    with sqlite3.connect(store.path) as old,sqlite3.connect(path) as new:old.backup(new)
    DemoLedger(path);DurableFixtureRiskBook(path);TaskManager(source/"diagnostics.sqlite3").close()
    manifest=m.backup(source,tmp_path/"backup",offline_confirmed=True)
    counts=manifest["databases"]["telemetry.sqlite3"]["table_counts"]
    assert counts["pdca_trial_families"]==1 and counts["pdca_trial_members"]==3
    m.restore(tmp_path/"backup",tmp_path/"restored")
    restored=TelemetryStore(tmp_path/"restored"/"telemetry.sqlite3")
    assert restored.pdca_checks(a["plan_id"])==[check]
    assert restored.pdca_actions(a["plan_id"])==[act]
    assert restored.check_pdca_plan(a["plan_id"],as_of=now())["family_context"]==check["family_context"]
    with sqlite3.connect(path) as db:db.execute("DROP TABLE pdca_trial_members")
    with pytest.raises(ValueError,match="schema"):m.backup(source,tmp_path/"bad-backup",offline_confirmed=True)


def test_forged_other_member_status_cannot_authorize_act(tmp_path):
    from ict_smc_quant.paper_attribution import canonical
    store,base,a,b,family=fixture(tmp_path)
    store.register_pdca_trial_family(family)
    for p in (base,a):run_trade(store,p)
    check=store.check_pdca_plan(a["plan_id"],as_of=now())
    body={k:v for k,v in check.items() if k!="check_id"}
    ctx=body["family_context"]
    ctx["members"]["b"]["status"]="descriptive_threshold_met"
    ctx["descriptive_member_count"]=2;ctx["status"]="all_member_checks_descriptive"
    altered=dict(body,check_id=digest(body))
    pdca.verify_check(a,altered)  # shape and local seal alone are not authenticity
    with sqlite3.connect(store.path) as db:
        db.execute("INSERT INTO pdca_checks VALUES (?,?,?)",(altered["check_id"],a["plan_id"],canonical(altered)))
    with pytest.raises(ValueError,match="stale"):
        pipeline().observe_pdca_check(store,a["plan_id"],altered["check_id"],actor="test")
    assert store.pdca_actions(a["plan_id"])==[]


def test_registration_after_empty_historical_check_is_not_retroactive(tmp_path):
    store,base,a,b,family=fixture(tmp_path)
    store.check_pdca_plan(b["plan_id"],as_of=now())
    with pytest.raises(ValueError,match="before"):store.register_pdca_trial_family(family)


def test_concurrent_registration_is_idempotent(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    store,base,a,b,family=fixture(tmp_path)
    with ThreadPoolExecutor(max_workers=4) as pool:
        results=list(pool.map(lambda _:TelemetryStore(store.path).register_pdca_trial_family(family),range(4)))
    assert results.count(True)==1 and results.count(False)==3
    assert store.check_pdca_plan(a["plan_id"],as_of=now())["family_context"]["registered_trial_count"]==2
