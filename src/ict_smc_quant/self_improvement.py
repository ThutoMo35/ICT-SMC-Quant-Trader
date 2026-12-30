"""Controlled self-reengineering: evidence-gated, versioned improvement proposals.

This module deliberately cannot edit the protected ICT/SMC baseline, risk policy,
execution authority, broker adapters or live-trading permissions. It records and
promotes isolated challenger configurations only after independent validation
and explicit human approval.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from datetime import datetime, timezone
from hashlib import sha256
import json
from types import MappingProxyType
from typing import Mapping


# Only non-risk strategy research parameters may be varied in this first release.
ALLOWED_PARAMETERS = frozenset({
    "ema_fast_period", "ema_slow_period", "atr_period",
    "minimum_evidence_score", "target_r_multiple",
})
FORBIDDEN_DOMAINS = frozenset({
    "baseline_strategy", "risk_policy", "risk_governor",
    "execution_authority", "broker_adapter", "credentials",
    "position_sizing", "leverage", "live_trading",
})


class ImprovementStage(str, Enum):
    OBSERVED = "observed"
    PROPOSED = "proposed"
    SHADOW_TESTED = "shadow_tested"
    WALK_FORWARD_VALIDATED = "walk_forward_validated"
    STRESS_TESTED = "stress_tested"
    APPROVED = "approved"
    PROMOTED = "promoted"
    REJECTED = "rejected"
    ROLLED_BACK = "rolled_back"


@dataclass(frozen=True, slots=True)
class GateConfig:
    minimum_trades: int = 100
    minimum_walk_forward_folds: int = 5
    maximum_overfit_gap: float = 0.20
    require_expectancy_improvement: bool = True
    require_drawdown_not_worse: bool = True


@dataclass(frozen=True, slots=True)
class EvaluationEvidence:
    trade_count: int
    walk_forward_folds: int
    candidate_net_expectancy_r: float
    baseline_net_expectancy_r: float
    candidate_max_drawdown_pct: float
    baseline_max_drawdown_pct: float
    overfit_gap: float
    costs_included: bool
    leakage_detected: bool
    risk_invariants_passed: bool
    slippage_stress_passed: bool
    evidence_ref: str

    def __post_init__(self):
        numeric = (
            self.candidate_net_expectancy_r, self.baseline_net_expectancy_r,
            self.candidate_max_drawdown_pct, self.baseline_max_drawdown_pct,
            self.overfit_gap,
        )
        if any(not isinstance(x, (int, float)) for x in numeric):
            raise ValueError("Evaluation metrics must be numeric")
        if any(x != x or abs(x) == float("inf") for x in numeric):
            raise ValueError("Evaluation metrics must be finite")
        if self.trade_count < 0 or self.walk_forward_folds < 0:
            raise ValueError("Trade and fold counts cannot be negative")
        if self.candidate_max_drawdown_pct < 0 or self.baseline_max_drawdown_pct < 0:
            raise ValueError("Drawdown percentages cannot be negative")
        if not self.evidence_ref.strip():
            raise ValueError("A reproducible evidence reference is required")


@dataclass(frozen=True, slots=True)
class ImprovementCandidate:
    candidate_id: str
    base_strategy_version: str
    protected_baseline_sha256: str
    changes: Mapping[str, float]
    rationale: str
    created_by: str

    def __post_init__(self):
        object.__setattr__(self, "changes", MappingProxyType(dict(self.changes)))


@dataclass(frozen=True, slots=True)
class AuditEvent:
    sequence: int
    candidate_id: str
    stage: ImprovementStage
    actor: str
    detail: str
    evidence_ref: str | None = None


@dataclass(slots=True)
class CandidateRecord:
    candidate: ImprovementCandidate
    stage: ImprovementStage = ImprovementStage.PROPOSED
    evidence: EvaluationEvidence | None = None
    approval_ref: str | None = None
    approver: str | None = None


class SelfReengineeringPipeline:
    """A deterministic proposal/evaluation/promotion state machine.

    Promotion changes only the active challenger reference. It never mutates
    the protected baseline or grants permission to send broker orders.
    """

    def __init__(
        self,
        protected_baseline_sha256: str,
        baseline_strategy_version: str,
        gates: GateConfig = GateConfig(),
    ):
        digest = protected_baseline_sha256.lower()
        if len(digest) != 64 or any(ch not in "0123456789abcdef" for ch in digest):
            raise ValueError("Protected baseline must be identified by a SHA-256 digest")
        if not baseline_strategy_version.strip():
            raise ValueError("Baseline strategy version is required")
        self._baseline_hash = digest
        self._baseline_version = baseline_strategy_version
        self.gates = gates
        self.records: dict[str, CandidateRecord] = {}
        self.audit_log: list[AuditEvent] = []
        self.active_candidate_id: str | None = None
        self._previous_active_candidate_id: str | None = None
        self.telemetry_observations: list[dict] = []

    def observe_telemetry(self, telemetry_store, account_id: str,
                          starting_equity: float, actor: str,
                          strategy_id: str | None = None) -> dict:
        """Capture measured broker outcomes and emit research flags, never orders.

        Operational observations may trigger investigation. They cannot bypass
        independent walk-forward, stress and human-approval gates.
        """
        if not actor.strip():
            raise ValueError("Telemetry observer identity is required")
        account_metrics = telemetry_store.performance_for_account(
            account_id, starting_equity, strategy_id
        )
        summary = telemetry_store.summary()
        perf = account_metrics["performance"]
        flags: list[str] = []
        if perf["trade_count"] == 0:
            flags.append("no_closed_trade_history")
        if account_metrics["trades_with_incomplete_costs"]:
            flags.append("incomplete_transaction_cost_coverage")
        if strategy_id is None:
            flags.append("strategy_attribution_not_isolated")
        if perf["trade_count"] and perf["expectancy"] <= 0:
            flags.append("non_positive_realized_expectancy")
        latest = summary.get("latest_snapshot") or {}
        if latest and latest.get("connection_state") != "healthy":
            flags.append("broker_connection_degradation")
        prior = next((item for item in reversed(self.telemetry_observations)
                      if item["account_id"] == account_id and item["strategy_id"] == (strategy_id or "all")), None)
        if prior:
            old_expectancy = prior["performance"]["expectancy"]
            if old_expectancy is not None and old_expectancy > 0 and perf["expectancy"] is not None and perf["expectancy"] < old_expectancy * 0.8:
                flags.append("realized_expectancy_deterioration")
            if (perf["max_drawdown_pct"] is not None and prior["performance"]["max_drawdown_pct"] is not None
                    and perf["max_drawdown_pct"] > prior["performance"]["max_drawdown_pct"] + 0.05):
                flags.append("drawdown_expansion")
        captured_at = datetime.now(timezone.utc).isoformat()
        observation_id = "obs-" + sha256(
            (account_id + "|" + str(strategy_id or "all") + "|" + captured_at).encode()
        ).hexdigest()[:20]
        observation = {
            "observation_id": observation_id, "captured_at_utc": captured_at,
            "account_id": account_id, "strategy_id": strategy_id or "all",
            "currency": account_metrics.get("currency"),
            "performance": perf,
            "cost_coverage_status": account_metrics["net_pnl_status"],
            "operational_event_count": summary.get("operational_events", 0),
            "latest_snapshot": latest, "research_flags": flags,
            "source": "PERSISTED_BROKER_TELEMETRY",
        }
        self.telemetry_observations.append(observation)
        self._audit(observation_id, ImprovementStage.OBSERVED, actor,
                    "Measured broker telemetry captured; flags: " + (", ".join(flags) or "none"))
        return observation

    def observe_pdca_check(self, telemetry_store, plan_id: str, check_id: str,
                           *, actor: str) -> dict:
        """Close the PDCA feedback loop with a durable recovery proposal.

        The store verifies the current evidence, not an arbitrary Check dict.
        A proposal is not a strategy candidate, validation or promotion.
        """
        action=telemetry_store.record_pdca_action(plan_id,check_id,actor=actor)
        if not any(event.candidate_id==action["act_id"] for event in self.audit_log):
            self._audit(action["act_id"], ImprovementStage.OBSERVED, action["actor"],
                        "PDCA research recovery: "+action["action"], action["act_id"])
        return action

    @property
    def protected_baseline_sha256(self) -> str:
        return self._baseline_hash

    def _audit(self, candidate_id: str, stage: ImprovementStage, actor: str,
               detail: str, evidence_ref: str | None = None) -> None:
        self.audit_log.append(AuditEvent(
            len(self.audit_log) + 1, candidate_id, stage, actor, detail, evidence_ref
        ))

    def propose(
        self, changes: Mapping[str, float], rationale: str, created_by: str,
        base_strategy_version: str | None = None,
        protected_baseline_sha256: str | None = None,
        forbidden_domains: tuple[str, ...] = (),
    ) -> ImprovementCandidate:
        if forbidden_domains and set(forbidden_domains) & FORBIDDEN_DOMAINS:
            raise ValueError("Proposal touches a protected or prohibited system domain")
        if not changes or len(changes) > 2:
            raise ValueError("Each research round must change one or two parameters only")
        if set(changes) - ALLOWED_PARAMETERS:
            raise ValueError("Proposal contains an unapproved or risk-sensitive parameter")
        if any(not isinstance(v, (int, float)) or v != v or abs(v) == float("inf")
               for v in changes.values()):
            raise ValueError("Candidate parameter values must be finite numbers")
        version = base_strategy_version or self._baseline_version
        digest = (protected_baseline_sha256 or self._baseline_hash).lower()
        if version != self._baseline_version or digest != self._baseline_hash:
            raise ValueError("Candidate must be based on the exact protected baseline")
        if not rationale.strip() or not created_by.strip():
            raise ValueError("Rationale and proposer identity are required")
        canonical = json.dumps({
            "base_version": version, "baseline_sha256": digest,
            "changes": dict(sorted(changes.items())), "rationale": rationale,
        }, sort_keys=True, separators=(",", ":"))
        candidate_id = "cand-" + sha256(canonical.encode()).hexdigest()[:20]
        if candidate_id in self.records:
            return self.records[candidate_id].candidate
        candidate = ImprovementCandidate(
            candidate_id, version, digest, changes, rationale, created_by
        )
        self.records[candidate_id] = CandidateRecord(candidate)
        self._audit(candidate_id, ImprovementStage.PROPOSED, created_by,
                    "Isolated challenger proposal created; baseline unchanged")
        return candidate

    def _record(self, candidate_id: str) -> CandidateRecord:
        try:
            return self.records[candidate_id]
        except KeyError as exc:
            raise KeyError("Unknown improvement candidate") from exc

    def _reject(self, record: CandidateRecord, actor: str, reason: str,
                evidence_ref: str | None = None) -> None:
        record.stage = ImprovementStage.REJECTED
        self._audit(record.candidate.candidate_id, record.stage, actor, reason, evidence_ref)

    def record_shadow_test(self, candidate_id: str, passed: bool,
                           actor: str, evidence_ref: str) -> ImprovementStage:
        record = self._record(candidate_id)
        if record.stage != ImprovementStage.PROPOSED:
            raise ValueError("Shadow testing must follow a new proposal")
        if not evidence_ref.strip():
            raise ValueError("Shadow-test evidence reference is required")
        if not passed:
            self._reject(record, actor, "Shadow test failed", evidence_ref)
        else:
            record.stage = ImprovementStage.SHADOW_TESTED
            self._audit(candidate_id, record.stage, actor, "Shadow test passed", evidence_ref)
        return record.stage

    def record_walk_forward(self, candidate_id: str, evidence: EvaluationEvidence,
                            actor: str) -> ImprovementStage:
        record = self._record(candidate_id)
        if record.stage != ImprovementStage.SHADOW_TESTED:
            raise ValueError("Walk-forward validation must follow shadow testing")
        record.evidence = evidence
        reasons = []
        g = self.gates
        if evidence.trade_count < g.minimum_trades:
            reasons.append("insufficient out-of-sample trades")
        if evidence.walk_forward_folds < g.minimum_walk_forward_folds:
            reasons.append("insufficient walk-forward folds")
        if not evidence.costs_included:
            reasons.append("transaction costs omitted")
        if evidence.leakage_detected:
            reasons.append("data leakage detected")
        if evidence.overfit_gap > g.maximum_overfit_gap:
            reasons.append("overfit gap exceeds threshold")
        if g.require_expectancy_improvement and evidence.candidate_net_expectancy_r <= evidence.baseline_net_expectancy_r:
            reasons.append("net expectancy did not improve on baseline")
        if g.require_drawdown_not_worse and evidence.candidate_max_drawdown_pct > evidence.baseline_max_drawdown_pct:
            reasons.append("drawdown worsened against baseline")
        if reasons:
            self._reject(record, actor, "; ".join(reasons), evidence.evidence_ref)
        else:
            record.stage = ImprovementStage.WALK_FORWARD_VALIDATED
            self._audit(candidate_id, record.stage, actor,
                        "Walk-forward gates passed", evidence.evidence_ref)
        return record.stage

    def record_stress_test(self, candidate_id: str, passed: bool,
                           actor: str, evidence_ref: str) -> ImprovementStage:
        record = self._record(candidate_id)
        if record.stage != ImprovementStage.WALK_FORWARD_VALIDATED:
            raise ValueError("Stress testing must follow walk-forward validation")
        evidence = record.evidence
        if not evidence or not evidence.risk_invariants_passed:
            passed = False
        if not evidence or not evidence.slippage_stress_passed:
            passed = False
        if not evidence_ref.strip():
            raise ValueError("Stress-test evidence reference is required")
        if not passed:
            self._reject(record, actor, "Risk-invariant or cost/slippage stress test failed", evidence_ref)
        else:
            record.stage = ImprovementStage.STRESS_TESTED
            self._audit(candidate_id, record.stage, actor,
                        "Risk invariants and cost/slippage stress tests passed", evidence_ref)
        return record.stage

    def approve(self, candidate_id: str, approver: str,
                approval_ref: str) -> ImprovementStage:
        record = self._record(candidate_id)
        if record.stage != ImprovementStage.STRESS_TESTED:
            raise ValueError("Explicit human approval requires all validation gates to pass")
        if not approver.strip() or not approval_ref.strip():
            raise ValueError("Approver identity and approval reference are required")
        record.approver, record.approval_ref = approver, approval_ref
        record.stage = ImprovementStage.APPROVED
        self._audit(candidate_id, record.stage, approver,
                    "Explicit human approval recorded", approval_ref)
        return record.stage

    def promote(self, candidate_id: str, actor: str) -> ImprovementStage:
        record = self._record(candidate_id)
        if record.stage != ImprovementStage.APPROVED or not record.approval_ref:
            raise ValueError("Only explicitly approved candidates can be promoted")
        if record.candidate.protected_baseline_sha256 != self._baseline_hash:
            raise ValueError("Protected baseline fingerprint changed; promotion blocked")
        self._previous_active_candidate_id = self.active_candidate_id
        self.active_candidate_id = candidate_id
        record.stage = ImprovementStage.PROMOTED
        self._audit(candidate_id, record.stage, actor,
                    "Promoted as isolated challenger; protected baseline and risk policy untouched",
                    record.evidence.evidence_ref if record.evidence else None)
        return record.stage

    def rollback(self, actor: str, reason: str) -> str | None:
        if self.active_candidate_id is None or not reason.strip():
            raise ValueError("No promoted challenger to roll back or rollback reason missing")
        current = self.active_candidate_id
        self.records[current].stage = ImprovementStage.ROLLED_BACK
        self.active_candidate_id = self._previous_active_candidate_id
        self._previous_active_candidate_id = None
        self._audit(current, ImprovementStage.ROLLED_BACK, actor,
                    "Challenger deactivated; " + reason)
        return self.active_candidate_id

    def status(self) -> dict:
        return {
            "baseline_strategy_version": self._baseline_version,
            "protected_baseline_sha256": self._baseline_hash,
            "active_challenger_id": self.active_candidate_id,
            "candidate_count": len(self.records),
            "stages": {key: value.stage.value for key, value in self.records.items()},
            "audit_event_count": len(self.audit_log),
            "execution_authority": "UNCHANGED_EXTERNAL_RISK_GOVERNOR",
            "live_trading_enabled": False,
        }
