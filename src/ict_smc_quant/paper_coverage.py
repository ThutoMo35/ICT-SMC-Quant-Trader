"""Causal decision-attempt coverage, distinct from simulated trade outcomes.

Completed runtime evaluations only. Counts are attempts, not independent
opportunities, and skipped scans/forecasts stay unknown, not zero.
"""
from collections import Counter
from dataclasses import asdict
import json
import re

from . import paper_attribution as paper

SCHEMA="paper-cycle-v1"
STATUSES={"abstain","stale_bars","market_diagnostic_block","blocked_dynamic_fx_settlement","risk_rejected","paper_pending"}
SCOPE=("evidence_mode","cohort_id","account_scope","instrument","venue","timeframe","strategy",
       "strategy_version","coverage_policy_id","side","horizon_bars","session","regime","account_currency","quote_currency")
HASH=re.compile(r"[a-f0-9]{64}")
CODE=re.compile(r"[A-Za-z0-9_-]{1,128}")


def make_receipt(*, runtime,bars,now,trace,policy,decision_id):
    last=bars[-1]
    scope=dict(evidence_mode=runtime.evidence_mode,cohort_id=runtime.cohort_id,
        account_scope=paper.account_scope(runtime.book.snapshot.account),instrument=runtime.instrument,venue=runtime.venue,
        timeframe=last.timeframe, strategy=policy["strategy"],strategy_version=policy["runtime_version"],
        coverage_policy_id=paper.digest(policy),side=policy["side"],horizon_bars=policy["horizon_bars"],
        session=trace["session"],regime=trace["regime"],account_currency=runtime.account_currency,quote_currency=runtime.quote_currency)
    scanned=trace["scan_ran"]
    result=dict(kind="paper_cycle",schema=SCHEMA,**scope,policy=policy,
        decided_at=now,bar_open=last.timestamp,latest_input_receipt=max(b.received_at for b in bars),
        primary_bars_sha256=paper.digest([asdict(b) for b in bars]),primary_bar_count=len(bars),
        status=trace["status"],reason=trace["reason"],scan_ran=scanned,
        candidate_count=len(trace["setup_ids"]) if scanned else None,
        candidate_ids_sha256=paper.digest(sorted(trace["setup_ids"])) if scanned else None,
        forecast_called=trace["forecast_called"],forecast_member_count=trace.get("forecast_member_count"),
        validated_model_version=trace.get("validated_model_version"),
        decision_receipt_id=decision_id,actual_broker_fill_verified=False,execution_authorized=False)
    return json.loads(paper.seal(result))


def _text(value):
    return type(value) is str and bool(value.strip()) and len(value)<=256


def _count(value):
    return type(value) is int and value>=0


def verify(receipt):
    """Canonical integrity and semantic checks; does not attest source identity."""
    try:
        raw=paper.canonical(receipt)
        body=dict(receipt);key=body.pop("receipt_id")
        if (key!=paper.digest(body) or body["kind"]!="paper_cycle" or body["schema"]!=SCHEMA
                or body["execution_authorized"] is not False or body["actual_broker_fill_verified"] is not False
                or body["evidence_mode"] not in paper.MODES or body["status"] not in STATUSES
                or not CODE.fullmatch(body["reason"])):
            raise ValueError("invalid paper cycle integrity")
        if (not all(_text(body[k]) for k in SCOPE if k!="horizon_bars")
            or not re.fullmatch(r"paper-[a-f0-9]{24}",body["account_scope"])
            or body["side"] not in ("buy","sell") or body["timeframe"].lower() not in ("15m","m15")
            or not _count(body["horizon_bars"]) or body["horizon_bars"]==0
            or not HASH.fullmatch(body["coverage_policy_id"]) or not HASH.fullmatch(body["primary_bars_sha256"])
            or not _count(body["primary_bar_count"]) or body["primary_bar_count"]==0):
            raise ValueError("invalid paper cycle scope")
        for k in ("account_currency","quote_currency"):
            if not re.fullmatch(r"[A-Za-z0-9]{1,12}",body[k]) or body[k].casefold() in ("unknown","unverified"):
                raise ValueError("invalid cycle currency")
        policy=body["policy"]
        if (body["coverage_policy_id"]!=paper.digest(policy) or not HASH.fullmatch(policy["python_source_sha256"])
            or any(policy[k]!=body[k] for k in ("strategy","side","horizon_bars","account_currency","quote_currency"))
            or policy["runtime_version"]!=body["strategy_version"]):
            raise ValueError("cycle configuration mismatch")
        if not paper._time(body["bar_open"])<paper._time(body["latest_input_receipt"])<=paper._time(body["decided_at"]):
            raise ValueError("invalid cycle chronology")
        if type(body["scan_ran"]) is not bool or type(body["forecast_called"]) is not bool:
            raise ValueError("invalid cycle gate evidence")
        n=body["candidate_count"];h=body["candidate_ids_sha256"]
        if body["scan_ran"]:
            if not _count(n) or not HASH.fullmatch(h):
                raise ValueError("invalid scanner evidence")
        elif n is not None or h is not None:
            raise ValueError("skipped scan cannot imply candidate count")
        members=body["forecast_member_count"];model=body["validated_model_version"]
        if body["forecast_called"]:
            if not body["scan_ran"] or not n or (members is not None and (not _count(members) or members>9)):
                raise ValueError("invalid forecast attempt")
        elif members is not None or model is not None:
            raise ValueError("skipped forecast cannot imply model count")
        if model is not None and (not HASH.fullmatch(model) or not members or members>8):
            raise ValueError("invalid validated forecast identity")
        linked=body["decision_receipt_id"]
        if body["status"]=="paper_pending":
            if not model or not HASH.fullmatch(linked) or body["reason"]!="reserved_in_simulation":
                raise ValueError("accepted cycle requires decision evidence")
        elif linked is not None or body["reason"]=="reserved_in_simulation":
            raise ValueError("blocked cycle cannot imply accepted decision")
        if body["reason"]=="no_setup" and (not body["scan_ran"] or n!=0 or body["forecast_called"]):
            raise ValueError("no-setup requires observed empty scan")
        if body["reason"]=="no_forecast" and (not body["forecast_called"] or members!=0):
            raise ValueError("no-forecast requires observed empty forecast")
        if body["reason"]=="reservation_rejected" and body["status"]!="risk_rejected":
            raise ValueError("invalid reservation status")
        return raw
    except (KeyError,TypeError,AttributeError,OverflowError) as exc:
        raise ValueError("invalid paper cycle receipt") from exc


def attempt_key(r):
    # The same exact evaluation time/profile may not be re-counted after restart.
    # Session and regime are derived observations, not caller retry identifiers.
    fields=[k for k in SCOPE if k not in ("session","regime")]
    return paper.digest({**{k:r[k] for k in fields},"decided_at":r["decided_at"]})


def scope(r):
    return {k:r[k] for k in SCOPE}


def verify_link(c,d):
    """No outcome can be inferred from an attempt, even for an accepted intent."""
    if c["decision_receipt_id"]!=d["receipt_id"] or c["decided_at"]!=d["issued_at"]:
        raise ValueError("paper cycle decision link mismatch")
    if any(c[k]!=d[k] for k in ("evidence_mode","cohort_id","account_scope","instrument","venue","timeframe",
        "strategy","strategy_version","side","horizon_bars","session","regime","primary_bars_sha256")):
        raise ValueError("paper cycle decision scope mismatch")
    if c["validated_model_version"]!=d["model_version"]:
        raise ValueError("paper cycle model link mismatch")
    if (c["primary_bar_count"]!=d["primary_bar_count"] or c["bar_open"]!=d["last_bar_open"]
            or c["latest_input_receipt"]!=d["latest_input_receipt"]
            or c["forecast_member_count"]!=len(d["model_members"])):
        raise ValueError("paper cycle input or member mismatch")
    common=set(d["policy"])-{"scanner_rule_version"}
    if any(c["policy"].get(k)!=d["policy"][k] for k in common):
        raise ValueError("paper cycle policy mismatch")


def summarize(rows):
    groups={}
    for r in rows:
        s=scope(r);key=paper.digest(s)
        g=groups.setdefault(key,dict(scope=s,first_decision_utc=r["decided_at"],last_decision_utc=r["decided_at"],
            attempt_count=0,scan_attempts=0,scans_with_candidates=0,
            observed_empty_scans=0,forecast_attempts=0,empty_forecasts=0,validated_forecasts=0,
            accepted_intents=0,risk_rejections=0,status_counts=Counter(),reason_counts=Counter()))
        if paper._time(r["decided_at"])<paper._time(g["first_decision_utc"]):
            g["first_decision_utc"]=r["decided_at"]
        if paper._time(r["decided_at"])>paper._time(g["last_decision_utc"]):
            g["last_decision_utc"]=r["decided_at"]
        g["attempt_count"]+=1;g["status_counts"][r["status"]]+=1;g["reason_counts"][r["reason"]]+=1
        g["scan_attempts"]+=int(r["scan_ran"])
        g["scans_with_candidates"]+=int(r["scan_ran"] and r["candidate_count"]>0)
        g["observed_empty_scans"]+=int(r["scan_ran"] and r["candidate_count"]==0)
        g["forecast_attempts"]+=int(r["forecast_called"])
        g["empty_forecasts"]+=int(r["forecast_called"] and r["forecast_member_count"]==0)
        g["validated_forecasts"]+=int(r["validated_model_version"] is not None)
        g["accepted_intents"]+=int(r["status"]=="paper_pending")
        g["risk_rejections"]+=int(r["status"]=="risk_rejected")
    for g in groups.values():
        g["scans_skipped"]=g["attempt_count"]-g["scan_attempts"]
        g["forecasts_skipped"]=g["attempt_count"]-g["forecast_attempts"]
        g["accepted_attempt_fraction"]=g["accepted_intents"]/g["attempt_count"]
    return {"groups":list(groups.values()),"attempt_count":len(rows),"evidence_basis":"completed_paper_runtime_evaluations_only",
            "independent_opportunities_verified":False,"missed_opportunity_profit":None,"execution_authorized":False}
