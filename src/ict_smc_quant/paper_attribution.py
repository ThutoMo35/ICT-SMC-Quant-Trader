"""Canonical decision/outcome evidence for non-routing paper simulations."""
from dataclasses import asdict
from datetime import datetime, timezone, timedelta
from functools import lru_cache
import hashlib
import json
from math import isfinite, isclose
from pathlib import Path

MODES={"PAPER_SIMULATION","HISTORICAL_REPLAY","PROSPECTIVE_PAPER","HYBRID_FORWARD"}
LIMIT_LIFETIME_SECONDS = 60


def _default(value):
    if isinstance(value,datetime) and value.utcoffset() is not None:
        return value.astimezone(timezone.utc).isoformat()
    raise TypeError("noncanonical evidence")


def canonical(value):
    return json.dumps(value,sort_keys=True,separators=(",",":"),allow_nan=False,default=_default)


def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


@lru_cache(maxsize=1)
def python_source_sha256():
    """Package Python source fingerprint, not an asserted Git commit or model hash."""
    root=Path(__file__).resolve().parent
    files=sorted(root.glob("*.py"))
    return digest([(p.name,hashlib.sha256(p.read_bytes()).hexdigest()) for p in files])


def models(estimates):
    members=sorted((dict(model_id=m.model_id,version=m.version,trained_through=m.trained_through,
                         available_at=m.available_at,gross_bps=m.gross_bps,uncertainty_bps=m.uncertainty_bps)
                    for m in estimates),key=lambda m:m["model_id"])
    identity=digest([{k:m[k] for k in ("model_id","version","trained_through")} for m in members])
    return identity,members


def seal(body):
    """Keep canonical JSON privately; callers receive a fresh decoded copy."""
    return canonical(dict(body,receipt_id=digest(body)))


def account_scope(account):
    return "paper-"+digest(["simulator-account",account])[:24]


def decision_receipt(*, key, candidate, bars, members, now, policy, proposal, target,
                     result, equity, actual_cost):
    primary=[asdict(b) for b in bars]
    source_ids=[b.source_id for b in bars if b.source_id is not None]
    evidence={k:result[k] for k in (
        "precision_entry_gate","top_down_gate","premium_discount_gate","zone_validation",
        "macro_calendar","positioning_context","options_exposure_context","feed_crosscheck","session_affinity","weekday_affinity","footprint_context",
        "fx_friction_review","model_pool_review","categorical_uncertainty","strategy_policy",
        "h4_m15_shadow","directional_shadow") if k in result}
    terms=asdict(proposal);terms.pop("account")
    body=dict(kind="paper_decision",schema="paper-attribution-v1",evidence_mode=key.evidence_mode,
        cohort_id=key.cohort_id,account_scope=key.account_scope,strategy=key.strategy,
        strategy_version=key.strategy_version,configuration_id=key.configuration_id,
        python_source_sha256=python_source_sha256(),model_version=key.version,
        model_members=members,instrument=key.instrument,venue=key.venue,timeframe=key.timeframe,
        side=key.side,session=key.session,regime=key.regime,setup_type=key.setup_type,
        setup_id=candidate.setup_id,scanner_rule_version=candidate.rule_version,horizon_bars=key.horizon_bars,
        issued_at=now,primary_bars_sha256=digest(primary),primary_bar_count=len(bars),
        first_bar_open=bars[0].timestamp,last_bar_open=bars[-1].timestamp,
        latest_input_receipt=max(b.received_at for b in bars),source_ids_sha256=digest(source_ids),
        source_ids_present=len(source_ids),context_evidence_sha256=digest(evidence),
        advisory_event_ids=result["event_ids"],policy=policy,
        proposal=terms,target=target,entry_equity=equity,
        forecast_conservative_net_bps=result["assessment"]["conservative_net_bps"],
        simulator_fixed_round_trip_cost=actual_cost,model_artifact_verified=False,
        actual_broker_fill_verified=False,execution_authorized=False)
    return seal(body)


def _holding_cap(policy):
    from .execution_engine import valid_max_holding_seconds
    protection=policy.get("protection",{})
    if not isinstance(protection,dict):
        raise ValueError("invalid simulation protection policy")
    cap=protection.get("max_holding_seconds")
    if not valid_max_holding_seconds(cap):
        raise ValueError("invalid simulation holding period")
    return cap


def outcome_receipt(decision_json, fill, exit_event):
    d=json.loads(decision_json)
    if fill.order_id!=d["setup_id"] or exit_event.order_id!=fill.order_id or not fill.at<exit_event.at:
        raise ValueError("unmatched simulation event")
    cap=_holding_cap(d["policy"])
    elapsed=(exit_event.at-fill.at).total_seconds()
    if exit_event.state not in ("stop_exit","target_exit","time_exit"):
        raise ValueError("unknown simulator exit")
    if exit_event.state=="time_exit" and (cap is None or elapsed<cap):
        raise ValueError("timed exit before the bound deadline")
    # Legacy outcomes omit elapsed-cap fields entirely. Capped outcomes
    # bind the exact fill-based deadline and any missing-quote delay.
    holding={} if cap is None else dict(
        holding_deadline=fill.at+timedelta(seconds=cap),
        holding_duration_seconds=elapsed,
        exit_after_deadline_seconds=max(0.,elapsed-cap))
    p=d["proposal"];units=p["quantity"]*p["multiplier"]*p["fx_to_account"]
    gross=(1 if p["side"]=="buy" else -1)*(exit_event.price-fill.price)*units
    net=exit_event.net_pnl;cost=d["simulator_fixed_round_trip_cost"]
    notional=fill.price*units
    if not all(isfinite(v) for v in (gross,net,cost,notional)) or notional<=0 or not isclose(gross-cost,net,rel_tol=1e-9,abs_tol=1e-8):
        raise ValueError("unreconciled simulator P&L")
    fields=("evidence_mode","cohort_id","account_scope","strategy","strategy_version","configuration_id",
            "python_source_sha256","model_version","instrument","venue","timeframe","side","session",
            "regime","setup_type","setup_id","horizon_bars","primary_bars_sha256")
    return seal({**{k:d[k] for k in fields}, **holding, "kind":"paper_outcome","schema":"paper-attribution-v1",
        "decision_receipt_id":d["receipt_id"],"issued_at":d["issued_at"],
        "account_currency":d["policy"]["account_currency"],"quote_currency":d["policy"]["quote_currency"],
        "simulated_fill_at":fill.at,"simulated_exit_at":exit_event.at,
        "simulated_entry_price":fill.price,"simulated_exit_price":exit_event.price,
        "exit_reason":exit_event.state,"gross_pnl":gross,"net_pnl":net,
        "reported_round_trip_cost":cost,"cost_basis":"SIMULATOR_FIXED_COST",
        "net_return_on_entry_equity":net/d["entry_equity"],
        "realized_net_bps_on_fill_notional":10000*net/notional,
        "forecast_conservative_net_bps":d["forecast_conservative_net_bps"],
        "forecast_realized_comparison_eligible":False,
        "comparison_reason":"fixed forecast horizon and conservative bound differ from variable protective exit",
        "entry_risk_cash":fill.entry_risk_cash,
        "favorable_excursion_r":exit_event.favorable_excursion_r,
        "adverse_excursion_r":exit_event.adverse_excursion_r,
        "actual_broker_fill_verified":False,"execution_authorized":False})


# Every outcome must describe precisely the same decision cohort. This is also
# the grouping key for the local evidence ledger; currencies are never pooled.
SCOPE_FIELDS=("evidence_mode","cohort_id","account_scope","strategy","strategy_version",
              "configuration_id","python_source_sha256","model_version","instrument",
              "venue","timeframe","side","session","regime","setup_type","horizon_bars")


def _number(value, *, positive=False, nonnegative=False):
    if (type(value) not in (int,float) or not isfinite(value) or
            (positive and value<=0) or (nonnegative and value<0)):
        raise ValueError("invalid paper receipt numeric value")
    return value


def _time(value):
    t=datetime.fromisoformat(value)
    if t.utcoffset() is None or t.utcoffset().total_seconds()!=0:
        raise ValueError("paper receipt must use UTC")
    return t


def _verify(receipt, kind):
    if not isinstance(receipt,dict):
        raise ValueError("paper receipt must be an object")
    raw=canonical(receipt)
    body=dict(receipt)
    receipt_id=body.pop("receipt_id")
    if (receipt_id!=digest(body) or body["kind"]!=kind or body["schema"]!="paper-attribution-v1"
            or body["actual_broker_fill_verified"] is not False or body["execution_authorized"] is not False
            or body["evidence_mode"] not in MODES):
        raise ValueError("invalid paper receipt integrity or authority")
    return raw


def verify_decision(receipt):
    """Validate local evidence integrity, not provenance/authenticity attestation."""
    try:
        raw=_verify(receipt,"paper_decision")
        if any(type(receipt[k]) is not str or not receipt[k].strip() for k in SCOPE_FIELDS if k!="horizon_bars"):
            raise ValueError("invalid decision scope")
        if type(receipt["horizon_bars"]) is not int or receipt["horizon_bars"]<=0:
            raise ValueError("invalid forecast horizon")
        import re
        if not re.fullmatch(r"paper-[0-9a-f]{24}",receipt["account_scope"]):
            raise ValueError("invalid paper account scope")
        for k in ("configuration_id","python_source_sha256","model_version","primary_bars_sha256","context_evidence_sha256","source_ids_sha256"):
            if not re.fullmatch(r"[0-9a-f]{64}",receipt[k]):
                raise ValueError("invalid evidence digest")
        p=receipt["proposal"]; policy=receipt["policy"]
        _holding_cap(policy)
        # Legacy decisions predate the separately recorded entry event.
        if "limit_lifetime_seconds" in policy:
            ttl = policy["limit_lifetime_seconds"]
            if type(ttl) is not int or ttl != LIMIT_LIFETIME_SECONDS:
                raise ValueError("invalid simulated limit lifetime")
        if (set(p)!={"side","entry","stop","quantity","multiplier","fx_to_account","cost_and_gap_reserve","required_margin"}
            or p["side"]!=receipt["side"] or p["side"] not in ("buy","sell")
            or receipt["configuration_id"]!=digest(policy) or receipt["model_artifact_verified"] is not False
            or receipt["python_source_sha256"]!=policy["python_source_sha256"]
            or receipt["strategy"]!=policy["strategy"] or receipt["strategy_version"]!=policy["runtime_version"]):
            raise ValueError("invalid decision configuration")
        for k in ("entry","stop","quantity","multiplier","fx_to_account","required_margin"):
            _number(p[k],positive=True)
        _number(p["cost_and_gap_reserve"],nonnegative=True)
        _number(receipt["target"],positive=True)
        _number(receipt["entry_equity"],positive=True)
        _number(receipt["forecast_conservative_net_bps"])
        cost=_number(receipt["simulator_fixed_round_trip_cost"],nonnegative=True)
        if cost!=policy["simulator_fixed_round_trip_cost"] or cost>p["cost_and_gap_reserve"]:
            raise ValueError("invalid simulator cost")
        for k in ("account_currency","quote_currency"):
            if not re.fullmatch(r"[A-Za-z0-9]{1,12}",policy[k]) or policy[k].casefold() in {"unknown","unverified"}:
                raise ValueError("invalid paper currency")
        issued=_time(receipt["issued_at"])
        if not _time(receipt["first_bar_open"])<=_time(receipt["last_bar_open"])<_time(receipt["latest_input_receipt"])<=issued:
            raise ValueError("invalid decision chronology")
        if not isinstance(receipt["setup_id"],str) or not receipt["setup_id"].strip():
            raise ValueError("invalid setup identifier")
        return raw
    except (KeyError,TypeError,OverflowError,AttributeError) as exc:
        raise ValueError("invalid paper decision receipt") from exc


def verify_outcome(receipt,decision):
    """Recompute the outcome from its bound simulator events and immutable terms."""
    from types import SimpleNamespace
    try:
        raw=_verify(receipt,"paper_outcome")
        parent=verify_decision(decision)
        if not _time(decision["issued_at"])<_time(receipt["simulated_fill_at"])<_time(receipt["simulated_exit_at"]):
            raise ValueError("invalid paper outcome chronology")
        if receipt["exit_reason"] not in ("stop_exit","target_exit","time_exit"):
            raise ValueError("not a settled protective exit")
        fill=SimpleNamespace(order_id=decision["setup_id"],at=_time(receipt["simulated_fill_at"]),
            price=_number(receipt["simulated_entry_price"],positive=True),
            entry_risk_cash=_number(receipt["entry_risk_cash"],positive=True))
        exit_event=SimpleNamespace(order_id=fill.order_id,at=_time(receipt["simulated_exit_at"]),
            price=_number(receipt["simulated_exit_price"],positive=True),net_pnl=_number(receipt["net_pnl"]),
            state=receipt["exit_reason"],
            favorable_excursion_r=_number(receipt["favorable_excursion_r"],nonnegative=True),
            adverse_excursion_r=_number(receipt["adverse_excursion_r"],nonnegative=True))
        # Recomputed canonical payload also checks every scope field, currencies,
        # cost reconciliation and unsupported forecast-comparison claim.
        if outcome_receipt(parent,fill,exit_event)!=raw:
            raise ValueError("paper outcome differs from bound decision")
        return raw
    except (KeyError,TypeError,OverflowError,AttributeError,ZeroDivisionError) as exc:
        raise ValueError("invalid paper outcome receipt") from exc
