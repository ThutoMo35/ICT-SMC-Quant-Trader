"""Frozen paper-intelligence improvement plans; no order or promotion authority.

A PDCA cohort is an ordinary UnifiedRuntime cohort with a content-addressed
plan in its existing telemetry ledger. Plan and Do use the existing decision,
cycle and outcome evidence contracts; Check/Act must not be inferred from
registration or a simulated fill.
"""
from math import isfinite
import json
import re

from . import paper_attribution as paper
from . import paper_coverage as coverage
from . import paper_entries as entries

PREFIX = "pdca-"
SCHEMA = "pdca-plan-v1"
SCOPE = tuple(k for k in coverage.SCOPE if k != "cohort_id")
HASH = re.compile(r"[a-f0-9]{64}")


def is_pdca(cohort_id):
    return isinstance(cohort_id, str) and cohort_id.startswith(PREFIX)


def make_plan(*, scope, configuration_id, model_version, python_source_sha256,
              training_cutoff, decision_start, decision_end, settle_by,
              baseline_ref, minimum_closed, minimum_expectancy_bps):
    """Seal a research hypothesis before any receipt uses its cohort."""
    body = dict(schema=SCHEMA, kind="pdca_plan", scope=dict(scope),
                configuration_id=configuration_id, model_version=model_version,
                python_source_sha256=python_source_sha256,
                training_cutoff=training_cutoff, decision_start=decision_start,
                decision_end=decision_end, settle_by=settle_by,
                baseline_ref=baseline_ref, minimum_closed=minimum_closed,
                minimum_expectancy_bps=minimum_expectancy_bps,
                execution_authorized=False, promotion_authorized=False)
    # Canonical date representation in JSON, including aware datetime inputs.
    body = json.loads(paper.canonical(body))
    result = dict(body, plan_id=PREFIX + paper.digest(body))
    verify_plan(result)
    return result


def verify_plan(plan):
    """Integrity and chronological checks; does not attest baseline/model artifacts."""
    try:
        raw = paper.canonical(plan)
        body = dict(plan)
        plan_id = body.pop("plan_id")
        required = {"schema", "kind", "scope", "configuration_id", "model_version",
                    "python_source_sha256", "training_cutoff", "decision_start",
                    "decision_end", "settle_by", "baseline_ref", "minimum_closed",
                    "minimum_expectancy_bps", "execution_authorized", "promotion_authorized"}
        if (set(body) != required or body["schema"] != SCHEMA or body["kind"] != "pdca_plan"
                or plan_id != PREFIX + paper.digest(body)
                or body["execution_authorized"] is not False or body["promotion_authorized"] is not False):
            raise ValueError("invalid PDCA plan integrity")
        scope = body["scope"]
        if (set(scope) != set(SCOPE)
                or any(not isinstance(scope[k], str) or not scope[k].strip() or len(scope[k]) > 256
                       for k in SCOPE if k != "horizon_bars")
                or scope["evidence_mode"] not in paper.MODES
                or scope["side"] not in ("buy", "sell")
                or scope["timeframe"].lower() not in ("15m", "m15")
                or not re.fullmatch(r"paper-[a-f0-9]{24}", scope["account_scope"])
                or type(scope["horizon_bars"]) is not int or scope["horizon_bars"] <= 0):
            raise ValueError("invalid PDCA plan scope")
        for value in (body["configuration_id"], body["model_version"], body["python_source_sha256"],
                      scope["coverage_policy_id"], body["baseline_ref"]):
            if not HASH.fullmatch(value):
                raise ValueError("PDCA plan requires immutable identity")
        for field in ("account_currency", "quote_currency"):
            if (not re.fullmatch(r"[A-Za-z0-9]{1,12}", scope[field])
                    or scope[field].casefold() in {"unknown", "unverified"}):
                raise ValueError("invalid PDCA currency")
        cutoff, start, end, settle = (paper._time(body[k]) for k in
                                      ("training_cutoff", "decision_start", "decision_end", "settle_by"))
        if not cutoff < start < end <= settle:
            raise ValueError("invalid PDCA plan chronology")
        n, edge = body["minimum_closed"], body["minimum_expectancy_bps"]
        if type(n) is not int or not 1 <= n <= 20000 or type(edge) not in (int, float) or not isfinite(edge) or edge <= 0:
            raise ValueError("invalid PDCA acceptance threshold")
        return raw
    except (KeyError, TypeError, AttributeError, OverflowError) as exc:
        raise ValueError("invalid PDCA plan") from exc


def validate_runtime(plan, *, evidence_mode, instrument, venue, account_scope,
                     quote_currency, account_currency):
    verify_plan(plan)
    expected = dict(evidence_mode=evidence_mode, instrument=instrument, venue=venue,
                    account_scope=account_scope, quote_currency=quote_currency,
                    account_currency=account_currency)
    if any(plan["scope"][k] != v for k, v in expected.items()):
        raise ValueError("PDCA runtime scope differs from plan")


def validate_window(plan, now, version, side, horizon_bars):
    verify_plan(plan)
    if (not paper._time(plan["decision_start"]) <= now < paper._time(plan["decision_end"])
            or plan["scope"]["strategy_version"] != version or plan["scope"]["side"] != side
            or plan["scope"]["horizon_bars"] != horizon_bars):
        raise ValueError("PDCA decision outside frozen plan")


def validate_profile(plan, profile, timeframe, session, regime):
    verify_plan(plan)
    if (paper.digest(profile) != plan["scope"]["coverage_policy_id"]
            or profile["python_source_sha256"] != plan["python_source_sha256"]
            or timeframe != plan["scope"]["timeframe"] or session != plan["scope"]["session"]
            or regime != plan["scope"]["regime"]):
        raise ValueError("PDCA coverage profile differs from plan")


def validate_cycle(plan, receipt):
    verify_plan(plan)
    coverage.verify(receipt)
    if receipt["cohort_id"] != plan["plan_id"] or any(receipt[k] != plan["scope"][k] for k in SCOPE):
        raise ValueError("PDCA cycle scope differs from plan")
    validate_window(plan, paper._time(receipt["decided_at"]), receipt["strategy_version"],
                    receipt["side"], receipt["horizon_bars"])
    if (receipt["policy"]["python_source_sha256"] != plan["python_source_sha256"]
            or receipt["validated_model_version"] not in (None, plan["model_version"])):
        raise ValueError("PDCA cycle version differs from plan")


def validate_decision(plan, receipt):
    verify_plan(plan)
    paper.verify_decision(receipt)
    if receipt["cohort_id"] != plan["plan_id"]:
        raise ValueError("PDCA decision scope differs from plan")
    for k in SCOPE:
        if k == "coverage_policy_id":
            continue  # full coverage configuration checked on the linked cycle
        actual = receipt["policy"][k] if k in ("account_currency", "quote_currency") else receipt[k]
        if plan["scope"][k] != actual:
            raise ValueError("PDCA decision scope differs from plan")
    for k in ("configuration_id", "model_version", "python_source_sha256"):
        if receipt[k] != plan[k]:
            raise ValueError("PDCA decision version differs from plan")
    validate_window(plan, paper._time(receipt["issued_at"]), receipt["strategy_version"],
                    receipt["side"], receipt["horizon_bars"])
    if any(paper._time(m["trained_through"]) > paper._time(plan["training_cutoff"])
           for m in receipt["model_members"]):
        raise ValueError("PDCA model trained beyond frozen cutoff")


# Check is necessarily descriptive. The local ledger has no independently
# attested quote path, account equity curve, trial denominator or power claim.
CHECK_SCHEMA = "pdca-check-v1"
COMPARE_SCOPE = tuple(k for k in SCOPE
                      if k not in ("strategy", "strategy_version", "coverage_policy_id"))
RISK_COST_FIELDS = ("risk_limits", "max_spread", "simulator_fixed_round_trip_cost",
                    "cost_bps", "quote_currency", "account_currency")


def _cohort_summary(plan, cycles, decisions, observed_entries, outcomes, as_of):
    """Verify one exact set of existing receipts, not a second trade ledger."""
    from math import fsum

    cs, ds, es, os = {}, {}, {}, {}
    for c in cycles:
        validate_cycle(plan, c)
        if c["decided_at"] in cs or paper._time(c["decided_at"]) > as_of:
            raise ValueError("duplicate or future PDCA cycle")
        cs[c["decided_at"]] = c
    for d in decisions:
        validate_decision(plan, d)
        key = d["receipt_id"]
        if key in ds or paper._time(d["issued_at"]) > as_of:
            raise ValueError("duplicate or future PDCA decision")
        ds[key] = d
    for e in observed_entries:
        parent = e["decision_receipt_id"]
        if parent not in ds or parent in es:
            raise ValueError("unknown or duplicate PDCA entry parent")
        entries.verify(e, ds[parent])
        if paper._time(e["at"]) > as_of:
            raise ValueError("future PDCA entry")
        es[parent] = e
    for o in outcomes:
        parent = o["decision_receipt_id"]
        if parent not in ds or parent in os:
            raise ValueError("unknown or duplicate PDCA outcome parent")
        paper.verify_outcome(o, ds[parent])
        entries.reconcile(ds[parent],es.get(parent),o)
        if paper._time(o["simulated_exit_at"]) > as_of:
            raise ValueError("future PDCA outcome")
        os[parent] = o

    linked = set()
    pairs = {}
    for when, c in cs.items():
        parent = c["decision_receipt_id"]
        if parent is None:
            # A completed no-entry evaluation is not a trade or a win/loss.
            pairs[when] = None
            continue
        if parent in linked or parent not in ds:
            raise ValueError("missing or duplicated PDCA cycle link")
        coverage.verify_link(c, ds[parent])
        linked.add(parent)
        o = os.get(parent)
        if o is not None and paper._time(o["simulated_exit_at"]) <= paper._time(plan["settle_by"]):
            pairs[when] = o["net_return_on_entry_equity"] * 10000
        else:
            pairs[when] = None
    in_window = [o for o in os.values()
                 if paper._time(o["simulated_exit_at"]) <= paper._time(plan["settle_by"])]
    vals = [o["net_return_on_entry_equity"] * 10000 for o in in_window]
    if not all(isfinite(v) for v in vals):
        raise ValueError("non-finite PDCA return")
    try:
        expectancy = fsum(vals) / len(vals) if vals else None
    except OverflowError as exc:
        raise ValueError("non-finite PDCA aggregate") from exc
    # Reuse the newly integrated paper entry reconciliation: a terminal
    # expiry/cancellation is observed nonfill, not unknown or a closed loss.
    rows=[(d["issued_at"],d["side"],d["proposal"]["entry"],es.get(k),os.get(k))
          for k,d in ds.items()]
    entry_summary=entries.summarize(rows,list(os.values())) if rows else {
        "unknown_count":0,"unsettled_fill_count":0,"expired_count":0,
        "cancelled_count":0,"nonfill_reasons":{}}
    late_entries=sum(paper._time(e["at"])>paper._time(plan["settle_by"]) for e in es.values())
    # Reuse the existing coverage projection to retain actual abstention/
    # rejection reasons for the subsequent Act proposal. No duplicate counting.
    projection = coverage.summarize(cycles)
    group = projection["groups"][0] if projection["groups"] else {}
    summary = dict(attempt_count=len(cs), accepted_count=len(ds),
                   cycle_status_counts=dict(group.get("status_counts",{})),
                   cycle_reason_counts=dict(group.get("reason_counts",{})),
                   risk_rejections=group.get("risk_rejections",0),
                   no_entry_count=sum(c["decision_receipt_id"] is None for c in cs.values()),
                   linked_decision_count=len(linked), unlinked_decision_count=len(set(ds)-linked),
                   closed_in_window=len(vals),
                   unresolved_count=entry_summary["unknown_count"]+entry_summary["unsettled_fill_count"],
                   expired_count=entry_summary["expired_count"],cancelled_count=entry_summary["cancelled_count"],
                   nonfill_reasons=entry_summary["nonfill_reasons"],
                   late_entry_count=late_entries,late_outcome_count=len(os)-len(vals),
                   expectancy_entry_equity_bps=expectancy,
                   wins=sum(v>0 for v in vals), losses=sum(v<0 for v in vals),
                   breakeven=sum(v==0 for v in vals))
    source = dict(cycles=sorted(c["receipt_id"] for c in cycles),
                  decisions=sorted(ds), entries=sorted(e["receipt_id"] for e in observed_entries),
                  outcomes=sorted(o["receipt_id"] for o in outcomes))
    # The plan binds the full coverage policy, so identical hashes imply
    # identical fields for every recorded cycle. Compare explicit cost/risk
    # fields rather than requiring candidate and baseline strategies be equal.
    risk_cost = None if not cs else paper.digest({k:next(iter(cs.values()))["policy"][k]
                                                for k in RISK_COST_FIELDS})
    return summary, cs, pairs, paper.digest(source), risk_cost


def evaluate_check(plan, candidate, *, as_of, baseline_plan=None, baseline=None):
    """Evaluate sealed local receipts against the referenced matched baseline.

    No outcome, even a positive descriptive difference, is economic
    qualification or permission to alter a model/risk policy.
    """
    from datetime import datetime, timezone
    from math import fsum

    verify_plan(plan)
    stamp = paper._time(json.loads(paper.canonical(as_of)))
    if stamp > datetime.now(timezone.utc):
        raise ValueError("PDCA Check cannot be future-dated")
    c, cc, cp, c_digest, cr = _cohort_summary(plan, *candidate, stamp)
    b = None
    b_digest = None
    paired = 0
    delta = None
    if baseline_plan is not None:
        verify_plan(baseline_plan)
        if baseline_plan["plan_id"] != PREFIX + plan["baseline_ref"] or baseline is None:
            raise ValueError("PDCA baseline identity differs from plan")
        b, bc, bp, b_digest, br = _cohort_summary(baseline_plan, *baseline, stamp)
    elif baseline is not None:
        raise ValueError("PDCA baseline has no registered plan")

    def incomplete(s):
        return (s["unresolved_count"] or s["unlinked_decision_count"]
                or s["late_entry_count"] or s["late_outcome_count"])

    # Reject comparison when the paired universe, initial market evidence,
    # explicit cost/risk or intended time windows differ. A missing attempt
    # is never treated as a flat return, and no-entry is not a closed trade.
    if stamp < paper._time(plan["settle_by"]):
        status = "awaiting_settlement_window"
    elif incomplete(c):
        status = "unresolved_candidate_evidence"
    elif not c["attempt_count"]:
        status = "no_attempt_evidence"
    elif not c["closed_in_window"]:
        status = "no_candidate_trades"
    elif b is None:
        status = "baseline_unavailable"
    elif (any(plan["scope"][k] != baseline_plan["scope"][k] for k in COMPARE_SCOPE)
          or any(plan[k] != baseline_plan[k] for k in
                 ("training_cutoff","decision_start","decision_end","settle_by"))
          or (cr is not None and br is not None and cr != br)):
        status = "baseline_scope_mismatch"
    elif incomplete(b):
        status = "unresolved_baseline_evidence"
    elif (not bc or set(cc) != set(bc)
          or any(cc[t]["primary_bars_sha256"] != bc[t]["primary_bars_sha256"]
                 or cc[t]["latest_input_receipt"] != bc[t]["latest_input_receipt"] for t in cc)):
        status = "unmatched_attempt_evidence"
    elif not b["closed_in_window"]:
        status = "no_baseline_trades"
    else:
        # The paired comparison is deliberately restricted to same-time
        # settled trades. Different abstentions are coverage, not imputed
        # returns. A selection-sensitive subset cannot pass this checkpoint.
        both = [t for t in cc if cp[t] is not None and bp[t] is not None]
        paired = len(both)
        if paired != c["closed_in_window"] or paired != b["closed_in_window"]:
            status = "unmatched_closed_trades"
        elif paired < max(plan["minimum_closed"], baseline_plan["minimum_closed"]):
            status = "insufficient_closed_sample"
        else:
            try:
                delta = fsum(cp[t]/paired-bp[t]/paired for t in both)
            except OverflowError as exc:
                raise ValueError("non-finite PDCA differential") from exc
            if not isfinite(delta):
                raise ValueError("non-finite PDCA differential")
            status = ("descriptive_threshold_met" if
                      c["expectancy_entry_equity_bps"] >= plan["minimum_expectancy_bps"] and delta > 0
                      else "descriptive_threshold_not_met")

    body = dict(schema=CHECK_SCHEMA, kind="pdca_check", plan_id=plan["plan_id"],
                baseline_plan_id=None if baseline_plan is None else baseline_plan["plan_id"],
                as_of=stamp.isoformat(), candidate_evidence_sha256=c_digest,
                baseline_evidence_sha256=b_digest, candidate=c, baseline=b,
                paired_closed_count=paired, paired_delta_entry_equity_bps=delta,
                status=status, statistical_qualification="unverified",
                path_metrics_reason="continuous reconciled equity path unavailable",
                actual_broker_fill_verified=False, execution_authorized=False,
                promotion_authorized=False)
    receipt=dict(body, check_id=paper.digest(body))
    verify_check(plan,receipt)
    return receipt


CHECK_STATUSES = frozenset({
    "awaiting_settlement_window", "no_attempt_evidence", "unresolved_candidate_evidence",
    "no_candidate_trades", "baseline_unavailable", "baseline_scope_mismatch",
    "unresolved_baseline_evidence", "unmatched_attempt_evidence", "no_baseline_trades",
    "unmatched_closed_trades", "insufficient_closed_sample",
    "descriptive_threshold_met", "descriptive_threshold_not_met",
})



FAMILY_CHECK_SCHEMA = "pdca-check-v2"
FAMILY_DESCRIPTIVE = frozenset({"descriptive_threshold_met","descriptive_threshold_not_met"})


def attach_family_context(plan, check, *, family_id, registration_sha256, trial_id, member_checks):
    """Extend a core Check with the complete declared local-family denominator."""
    verify_check(plan,check)
    members={k:dict(plan_id=v["plan_id"],status=v["status"],
                    attempt_count=v["candidate"]["attempt_count"],
                    evidence_key=check_evidence_key(v))
             for k,v in sorted(member_checks.items())}
    descriptive=sum(v["status"] in FAMILY_DESCRIPTIVE for v in members.values())
    context=dict(family_id=family_id,registration_sha256=registration_sha256,trial_id=trial_id,
                 registered_trial_count=len(members),descriptive_member_count=descriptive,members=members,
                 status="all_member_checks_descriptive" if descriptive==len(members) else "incomplete_family",
                 statistical_qualification="unverified",daily_path_inference_available=False,
                 global_trial_denominator_verified=False,promotion_authorized=False,execution_authorized=False)
    body={k:v for k,v in check.items() if k!="check_id"}
    body.update(schema=FAMILY_CHECK_SCHEMA,family_context=context)
    result=dict(body,check_id=paper.digest(body))
    verify_check(plan,result)
    return result


def _verify_family_context(body):
    c=body["family_context"]
    if (set(c)!={"family_id","registration_sha256","trial_id","registered_trial_count",
                "descriptive_member_count","members","status","statistical_qualification",
                "daily_path_inference_available","global_trial_denominator_verified",
                "promotion_authorized","execution_authorized"}
            or not HASH.fullmatch(c["family_id"]) or not HASH.fullmatch(c["registration_sha256"])
            or c["statistical_qualification"]!="unverified"
            or any(c[k] is not False for k in ("daily_path_inference_available",
                    "global_trial_denominator_verified","promotion_authorized","execution_authorized"))
            or type(c["members"]) is not dict or not 2<=len(c["members"])<=192
            or type(c["registered_trial_count"]) is not int or c["registered_trial_count"]!=len(c["members"])
            or type(c["descriptive_member_count"]) is not int or c["trial_id"] not in c["members"]):
        raise ValueError("invalid PDCA family context")
    ids=[]
    for k,v in c["members"].items():
        if (not isinstance(k,str) or not k or set(v)!={"plan_id","status","attempt_count","evidence_key"}
                or not is_pdca(v["plan_id"]) or not HASH.fullmatch(v["plan_id"][len(PREFIX):])
                or v["status"] not in CHECK_STATUSES or type(v["attempt_count"]) is not int
                or v["attempt_count"]<0 or not HASH.fullmatch(v["evidence_key"])):
            raise ValueError("invalid PDCA family member")
        ids.append(v["plan_id"])
    own=c["members"][c["trial_id"]]
    core={k:v for k,v in body.items() if k!="family_context"}
    core["schema"]=CHECK_SCHEMA
    n=sum(v["status"] in FAMILY_DESCRIPTIVE for v in c["members"].values())
    if (len(ids)!=len(set(ids)) or own["plan_id"]!=body["plan_id"] or own["status"]!=body["status"]
            or own["attempt_count"]!=body["candidate"]["attempt_count"]
            or own["evidence_key"]!=check_evidence_key(core)
            or c["descriptive_member_count"]!=n
            or c["status"]!=("all_member_checks_descriptive" if n==len(ids) else "incomplete_family")):
        raise ValueError("PDCA family member contradicts Check")



def verify_check(plan, receipt):
    """Validate an immutable Check record's shape and local evidence identity.

    This does not authenticate its origin or prove historical evidence remains
    unchanged. Act must independently re-evaluate the current ledger.
    """
    verify_plan(plan)
    try:
        body = dict(receipt)
        check_id = body.pop("check_id")
        fields = {"schema", "kind", "plan_id", "baseline_plan_id", "as_of",
                  "candidate_evidence_sha256", "baseline_evidence_sha256",
                  "candidate", "baseline", "paired_closed_count",
                  "paired_delta_entry_equity_bps", "status", "statistical_qualification",
                  "path_metrics_reason", "actual_broker_fill_verified",
                  "execution_authorized", "promotion_authorized"}
        family=body["schema"]==FAMILY_CHECK_SCHEMA
        if family:fields.add("family_context")
        if (set(body) != fields or check_id != paper.digest(body)
                or body["schema"] not in (CHECK_SCHEMA,FAMILY_CHECK_SCHEMA) or body["kind"] != "pdca_check"
                or body["plan_id"] != plan["plan_id"] or body["status"] not in CHECK_STATUSES
                or body["statistical_qualification"] != "unverified"
                or body["path_metrics_reason"] != "continuous reconciled equity path unavailable"
                or any(body[k] is not False for k in ("actual_broker_fill_verified",
                                                      "execution_authorized", "promotion_authorized"))
                or not HASH.fullmatch(body["candidate_evidence_sha256"])):
            raise ValueError("invalid PDCA Check receipt")
        paper._time(body["as_of"])
        if body["baseline"] is None:
            if body["baseline_plan_id"] is not None or body["baseline_evidence_sha256"] is not None:
                raise ValueError("unbound PDCA baseline")
        elif (body["baseline_plan_id"] != PREFIX + plan["baseline_ref"]
              or not HASH.fullmatch(body["baseline_evidence_sha256"])):
            raise ValueError("invalid PDCA baseline identity")
        counts = ("attempt_count","accepted_count","no_entry_count","linked_decision_count",
                  "unlinked_decision_count","closed_in_window","unresolved_count",
                  "late_entry_count","late_outcome_count","expired_count","cancelled_count",
                  "wins","losses","breakeven","risk_rejections")
        for s in (body["candidate"],body["baseline"]):
            if s is None:
                continue
            if (set(s)!=set(counts)|{"expectancy_entry_equity_bps","cycle_status_counts","cycle_reason_counts","nonfill_reasons"}
                    or any(type(s[k]) is not int or s[k]<0 for k in counts)
                    or s["linked_decision_count"]+s["unlinked_decision_count"]!=s["accepted_count"]
                    or s["linked_decision_count"]+s["no_entry_count"]!=s["attempt_count"]
                    or s["closed_in_window"]+s["late_outcome_count"]+s["unresolved_count"]
                       +s["expired_count"]+s["cancelled_count"]!=s["accepted_count"]
                    or s["late_entry_count"]>s["accepted_count"]
                    or s["wins"]+s["losses"]+s["breakeven"]!=s["closed_in_window"]
                    or s["risk_rejections"]>s["no_entry_count"]):
                raise ValueError("inconsistent PDCA Check counts")
            for k in ("cycle_status_counts","cycle_reason_counts"):
                if (not isinstance(s[k],dict) or any(not isinstance(k2,str) or not k2 or
                        type(v) is not int or v<=0 for k2,v in s[k].items())
                        or sum(s[k].values())!=s["attempt_count"]):
                    raise ValueError("inconsistent PDCA Check coverage")
            nonfills=s["nonfill_reasons"]
            if (not isinstance(nonfills,dict) or any(not isinstance(k,str) or not k or
                        type(v) is not int or v<=0 for k,v in nonfills.items())
                    or sum(nonfills.values())!=s["expired_count"]+s["cancelled_count"]
                    or nonfills.get("expiry",0)!=s["expired_count"]):
                raise ValueError("inconsistent PDCA nonfill counts")
            edge=s["expectancy_entry_equity_bps"]
            if ((s["closed_in_window"]==0 and edge is not None)
                    or (s["closed_in_window"]>0 and (type(edge) not in (int,float) or not isfinite(edge)))):
                raise ValueError("invalid PDCA Check expectancy")
        candidate=body["candidate"]
        baseline=body["baseline"]
        n,delta=body["paired_closed_count"],body["paired_delta_entry_equity_bps"]
        if (type(n) is not int or n<0 or n>candidate["closed_in_window"]
                or n>(baseline["closed_in_window"] if baseline is not None else 0)
                or (delta is not None and (not n or type(delta) not in (int,float) or not isfinite(delta)))):
            raise ValueError("invalid PDCA paired Check")
        descriptive=body["status"] in ("descriptive_threshold_met","descriptive_threshold_not_met")
        if descriptive!=(delta is not None):
            raise ValueError("PDCA Check status contradicts paired evidence")
        if descriptive:
            if (n!=candidate["closed_in_window"] or n!=baseline["closed_in_window"]
                    or n<plan["minimum_closed"] or paper._time(body["as_of"])<paper._time(plan["settle_by"])
                    or (body["status"]=="descriptive_threshold_met") !=
                    (delta>0 and candidate["expectancy_entry_equity_bps"]>=plan["minimum_expectancy_bps"])):
                raise ValueError("PDCA Check descriptive threshold inconsistent")
        if family:_verify_family_context(body)
        return paper.canonical(receipt)
    except (KeyError,TypeError,AttributeError,OverflowError) as exc:
        raise ValueError("invalid PDCA Check receipt") from exc


ACT_SCHEMA = "pdca-act-v1"
# A descriptive threshold is not a promotion gate. Every disposition is a
# research/recovery proposal, not a new configuration or permission.
ACT_DISPOSITIONS = {
    "awaiting_settlement_window": "await_settlement",
    "no_attempt_evidence": "recover_evidence",
    "unresolved_candidate_evidence": "recover_evidence",
    "no_candidate_trades": "investigate_no_trade",
    "baseline_unavailable": "recover_evidence",
    "baseline_scope_mismatch": "recover_evidence",
    "unresolved_baseline_evidence": "recover_evidence",
    "unmatched_attempt_evidence": "recover_evidence",
    "no_baseline_trades": "investigate_no_trade",
    "unmatched_closed_trades": "recover_evidence",
    "insufficient_closed_sample": "extend_fresh_research",
    "descriptive_threshold_met": "independent_validation_required",
    "descriptive_threshold_not_met": "investigate_underperformance",
}


def check_evidence_key(check):
    """Ignore review time only, not any evidence, summary or disposition."""
    return paper.digest({k:v for k,v in check.items() if k not in ("check_id","as_of")})


def make_action(plan, check, *, actor, acted_at):
    """Create a typed, content-addressed recovery/validation proposal."""
    verify_check(plan,check)
    if not isinstance(actor,str) or not actor.strip() or len(actor)>128:
        raise ValueError("PDCA Act reviewer identity required")
    stamp=paper._time(json.loads(paper.canonical(acted_at)))
    if stamp < paper._time(check["as_of"]):
        raise ValueError("PDCA Act precedes Check")
    body=dict(schema=ACT_SCHEMA,kind="pdca_act",plan_id=plan["plan_id"],
              check_id=check["check_id"],action_key=check_evidence_key(check),
              candidate_evidence_sha256=check["candidate_evidence_sha256"],
              baseline_evidence_sha256=check["baseline_evidence_sha256"],
              check_status=check["status"],action=ACT_DISPOSITIONS[check["status"]],
              actor=actor,acted_at=stamp.isoformat(),
              decision_basis="historical_local_simulation_only",
              fresh_development_required=True,holdout_reuse_authorized=False,
              statistical_qualification="unverified",
              actual_broker_fill_verified=False,execution_authorized=False,
              promotion_authorized=False)
    if check["schema"]==FAMILY_CHECK_SCHEMA:
        family=check["family_context"]
        body.update(schema="pdca-act-v2",family_id=family["family_id"],
                    family_context_sha256=paper.digest(family))
        if check["status"] in FAMILY_DESCRIPTIVE and family["status"]!="all_member_checks_descriptive":
            body["action"]="recover_trial_family_evidence"
    return dict(body,act_id=paper.digest(body))


def verify_action(plan, check, receipt):
    """Reconstruct from its original Check; stored actions are historical."""
    try:
        expected=make_action(plan,check,actor=receipt["actor"],acted_at=receipt["acted_at"])
        if paper.canonical(receipt)!=paper.canonical(expected):
            raise ValueError("PDCA Act receipt integrity failure")
        return paper.canonical(expected)
    except (KeyError,TypeError,AttributeError,OverflowError) as exc:
        raise ValueError("PDCA Act receipt integrity failure") from exc
