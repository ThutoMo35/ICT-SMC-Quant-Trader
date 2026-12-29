"""Canonical decision/outcome evidence for non-routing paper simulations."""
from dataclasses import asdict
from datetime import datetime, timezone
from functools import lru_cache
import hashlib
import json
from math import isfinite, isclose
from pathlib import Path

MODES={"PAPER_SIMULATION","HISTORICAL_REPLAY","PROSPECTIVE_PAPER","HYBRID_FORWARD"}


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
        "macro_calendar","feed_crosscheck","session_affinity","weekday_affinity","footprint_context",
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


def outcome_receipt(decision_json, fill, exit_event):
    d=json.loads(decision_json)
    if fill.order_id!=d["setup_id"] or exit_event.order_id!=fill.order_id or not fill.at<exit_event.at:
        raise ValueError("unmatched simulation event")
    p=d["proposal"];units=p["quantity"]*p["multiplier"]*p["fx_to_account"]
    gross=(1 if p["side"]=="buy" else -1)*(exit_event.price-fill.price)*units
    net=exit_event.net_pnl;cost=d["simulator_fixed_round_trip_cost"]
    notional=fill.price*units
    if not all(isfinite(v) for v in (gross,net,cost,notional)) or notional<=0 or not isclose(gross-cost,net,rel_tol=1e-9,abs_tol=1e-8):
        raise ValueError("unreconciled simulator P&L")
    fields=("evidence_mode","cohort_id","account_scope","strategy","strategy_version","configuration_id",
            "python_source_sha256","model_version","instrument","venue","timeframe","side","session",
            "regime","setup_type","setup_id","horizon_bars","primary_bars_sha256")
    return seal({**{k:d[k] for k in fields}, "kind":"paper_outcome","schema":"paper-attribution-v1",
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
