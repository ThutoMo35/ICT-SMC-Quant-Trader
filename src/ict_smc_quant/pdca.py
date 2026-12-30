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
