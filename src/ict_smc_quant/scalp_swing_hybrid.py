"""Causal precision-entry / swing-protection simulated strategy comparison.

No broker interface or strategy promotion. An independent ReservationBook
must accept every Intent; no sizing, exposure increase or stop relaxation.
Elapsed holding deadlines are enforced on observed simulator quotes;
complete historical/forward replay, carry and durable recovery remain gates.
"""
from __future__ import annotations
from dataclasses import dataclass, asdict
from datetime import datetime, timedelta
from hashlib import sha256
from math import isfinite
import json

from .risk_boundary import Proposal
from .execution_engine import Intent
from .structure_context import precision_entry_context

VERSION="ict-smc-scalp-swing-shadow-v2"


@dataclass(frozen=True, slots=True)
class HybridTrial:
    proposal: Proposal
    instrument: str
    venue: str
    decision_at: datetime
    evidence_id: str
    initial_price_risk: float
    scalp_max_hold_seconds: int = 1800
    hybrid_max_hold_seconds: int = 172800
    time_exit_verified: bool = True
    execution_authorized: bool = False


def plan_hybrid(m15,m1,proposal,*,as_of,higher_timeframes=None):
    """Same causal precision signal for two non-authorizing hypotheses.

    Entry/stop/quantity are provided by the existing candidate planner,
    not set by an LLM or inferred from a broker. No trade is submitted.
    """
    if type(proposal) is not Proposal:
        return None
    p=proposal
    try:
        if as_of.utcoffset()!=timedelta(0) or p.side not in ("buy","sell") or not isinstance(p.account,str) or not p.account:
            return None
        nums=(p.entry,p.stop,p.quantity,p.multiplier,p.fx_to_account,p.required_margin)
        if not all(type(x) in (int,float) and isfinite(x) and x>0 for x in nums):
            return None
        if type(p.cost_and_gap_reserve) not in (int,float) or not isfinite(p.cost_and_gap_reserve) or p.cost_and_gap_reserve<0:
            return None
        d=1 if p.side=="buy" else -1
        risk=d*(p.entry-p.stop)
        units=p.quantity*p.multiplier*p.fx_to_account
        if (risk<=0 or not isfinite(units) or units<=0 or not isfinite(risk*units)
                or p.cost_and_gap_reserve>risk*units/2
                or not isfinite(p.entry+d*3*risk) or p.entry+d*3*risk<=0):
            return None
        precision=precision_entry_context(m15,m1,as_of=as_of,higher_timeframes=higher_timeframes)
        if precision.get("status")!="shadow_aligned" or precision.get("direction")!=("bullish" if d==1 else "bearish"):
            return None
        trigger=precision["m1"]
        if not trigger["low"]<=p.entry<=trigger["high"]:
            return None
        if not (p.stop<trigger["low"] if d==1 else p.stop>trigger["high"]):
            return None
        scope=precision["top_down"]
        evidence=sha256(json.dumps({"policy":VERSION,"decision_at":as_of.isoformat(),
                    "precision":precision,"proposal":asdict(p)},sort_keys=True,
                    separators=(",",":"),allow_nan=False).encode()).hexdigest()
        return HybridTrial(p,scope["instrument"],scope["venue"],as_of,evidence,risk)
    except (ValueError,TypeError,AttributeError,KeyError,OverflowError):
        return None


def simulation_intent(trial,policy,order_id):
    """Build one existing simulator intent; caller runs arms in separate books.

    This helper is intentionally not a broker or live-trading route.
    No forecast/strategy approval or broker holding-time guarantee is implied.
    """
    if type(trial) is not HybridTrial or policy not in ("scalp","hybrid") or not isinstance(order_id,str) or not order_id.strip():
        raise ValueError("invalid simulated hybrid trial")
    if (trial.scalp_max_hold_seconds!=1800 or trial.hybrid_max_hold_seconds!=172800
            or trial.execution_authorized is not False or trial.time_exit_verified is not True):
        raise ValueError("unbound hybrid holding policy")
    p=trial.proposal;d=1 if p.side=="buy" else -1
    r=trial.initial_price_risk
    swing=policy=="hybrid"
    return Intent(order_id,p,trial.instrument,trial.venue,VERSION+":"+policy,
                  trial.evidence_id,"limit",p.entry+d*(3 if swing else 1)*r,
                  trial.decision_at,trial.decision_at+timedelta(minutes=1),
                  trailing_distance=r if swing else None,
                  breakeven_after=r if swing else None,
                  trailing_activation=2*r if swing else None,
                  trailing_step=.1*r if swing else None,
                  max_holding_seconds=trial.hybrid_max_hold_seconds if swing else trial.scalp_max_hold_seconds)
