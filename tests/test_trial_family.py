from datetime import date, datetime, timedelta, timezone
import pytest
from ict_smc_quant.trial_family import make_plan, make_receipt, review_family
from ict_smc_quant.paper_attribution import digest

T=datetime(2026,12,30,tzinfo=timezone.utc)
def fixture(n=140,ids=("a","b")):
    days=[(date(2024,1,1)+timedelta(days=i)).isoformat() for i in range(n)]
    p=make_plan(trials={i:digest(i) for i in ids},baseline_id="cash",baseline_config_sha256=digest("cash"),
                days=days,source_sha256=digest("source"),split_sha256=digest("split"),
                cost_sha256=digest("cost"),registered_at=T,scope="BTC venue unit-notional net daily")
    return p
def receipts(p):
    result=[]
    for k in [*p["trials"],p["baseline_id"]]:
        values={d:(0. if k=="cash" else ((i%5)-2)*.001+(.0004 if k=="a" else -.0002))
                for i,d in enumerate(p["days"])}
        result.append(make_receipt(p,k,observations=values,status="complete",reason=None,
                                    evidence_sha256=digest([k,values]),completed_at=T+timedelta(seconds=1)))
    return result
def review(p,r):
    return review_family(p,r,as_of=T+timedelta(seconds=2))
def test_frozen_family_and_paired_same_week_bootstrap():
    p=fixture();r=receipts(p);q=review(p,r)
    assert q["status"]=="diagnostic_only" and q["registered_trial_count"]==2
    assert q["selection_bias"]["raw_trial_count"]==2
    assert q["effective_trial_breadth"]==pytest.approx(1)
    assert q["paired"]["weeks"]==20 and q["paired"]["contrasts"]["a"]["mean_bps"]==pytest.approx(4)
    assert q["paired"]["contrasts"]["b"]["mean_bps"]==pytest.approx(-2)
    assert q["paired"]["contrasts"]["a"]["familywise_lower_bps"] is not None
    assert q==review(p,list(reversed(r)))
    assert not q["promotion_allowed"] and not q["independence_established"]
@pytest.mark.parametrize("state",["missing","failed","incomplete"])
def test_failed_or_missing_not_dropped(state):
    p=fixture();r=receipts(p);r.pop(0)
    if state!="missing":
        r.append(make_receipt(p,"a",observations={},status=state,reason="data error",
                               evidence_sha256=digest("failure"),completed_at=T+timedelta(seconds=1)))
    q=review(p,r)
    assert q["registered_trial_count"]==2 and q["attempt_status"]["a"]==state
    assert q["status"]=="unqualified_incomplete_family" and q["selection_bias"] is None and q["paired"] is None

def test_missing_day_not_zero_and_receipt_tampering():
    p=fixture();r=receipts(p)
    with pytest.raises(ValueError):
        make_receipt(p,"a",observations={p["days"][0]:0},status="complete",reason=None,
                      evidence_sha256=digest("incomplete"),completed_at=T+timedelta(seconds=1))
    with pytest.raises(ValueError):review(p,r+[r[0]])
    changed=dict(r[0],observations={**r[0]["observations"],p["days"][0]:.5})
    with pytest.raises(ValueError):review(p,[changed,*r[1:]])
    with pytest.raises(ValueError):review(dict(p,scope="other"),r)

def test_future_receipts_and_undeclared_trial_rejected():
    p=fixture();r=receipts(p)
    with pytest.raises(ValueError):review_family(p,r,as_of=T)
    with pytest.raises(ValueError):
        make_receipt(p,"other",observations={},status="failed",reason="oops",
                        evidence_sha256=digest("x"),completed_at=T)

def test_small_sample_keeps_denominator_but_no_familywise_interval():
    p=fixture(32);q=review(p,receipts(p))
    assert q["registered_trial_count"]==2
    assert q["paired"]["status"]=="insufficient_week_blocks"
    assert q["paired"]["contrasts"]["a"]["familywise_lower_bps"] is None


def test_actual_audit_runner_registers_every_weekday_variant_before_evaluation(monkeypatch,tmp_path):
    import importlib
    import sys
    import json
    from pathlib import Path
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]/"scripts"))
    runner=importlib.import_module("selection_bias_audit")
    monkeypatch.setattr(runner,"ALL_RULES",("a","b"))
    monkeypatch.setattr(runner,"load",lambda *a,**kw:([object()],[object()],[{"sha256":digest("data")}]))
    plan_path=tmp_path/"plan.json"
    def records(*a,**kw):
        frozen=json.loads(plan_path.read_text())
        assert len(frozen["trials"])==16
        # One missing variant and one invalid variant; all remain in denominator.
        out={(rule,day):[] for rule in ("a","b") for day in ("ALL",*range(7))}
        del out[("b",6)]
        out[("a",0)]=[{"at":runner.START,"log_account_proxy":{}}]
        return out
    monkeypatch.setattr(runner,"evaluate_period",records)
    r=runner.run(tmp_path,plan_output=plan_path)
    q=r["family_review"]
    assert q["registered_trial_count"]==16
    assert q["attempt_status"]["b:6"]=="missing" and q["attempt_status"]["a:0"]=="failed"
    assert q["selection_bias"] is None and q["paired"] is None
    assert r["report"] is None
    assert q["completed_trial_count"]==14
    with pytest.raises(FileExistsError):runner.run(tmp_path,plan_output=plan_path)


def test_offline_breadth_preserves_all_columns_without_relaxing_runtime_default():
    from ict_smc_quant.signal_metrics import forecast_error_breadth
    rows=[[float(i)]*144 for i in range(32)]
    with pytest.raises(ValueError):forecast_error_breadth(rows)
    r=forecast_error_breadth(rows,max_columns=192)
    assert r["models"]==144 and r["effective_error_breadth"]==pytest.approx(1)
    with pytest.raises(ValueError):forecast_error_breadth(rows,max_columns=193)


def test_pair_iterables_cannot_silently_collapse_duplicate_ids_or_dates():
    p=fixture()
    with pytest.raises(ValueError):make_plan(trials=[("a",digest("a")),("a",digest("b")),("b",digest("c"))],
        baseline_id="cash",baseline_config_sha256=digest("cash"),days=p["days"],source_sha256=digest("source"),
        split_sha256=digest("split"),cost_sha256=digest("cost"),registered_at=T,scope="test")
    with pytest.raises(ValueError):make_receipt(p,"a",observations=[(p["days"][0],0),(p["days"][0],.1)],
        status="incomplete",reason="duplicate day",evidence_sha256=digest("x"),completed_at=T+timedelta(seconds=1))
