"""Versioned broker terms and strategy-permission policy.

Evidence is explicit and dated. Unknown or stale terms never imply permission.
This is a decision-support gate, not a legal opinion or a substitute for the
current agreement with the exact contracting broker entity.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from datetime import date
from enum import Enum
from typing import Mapping


class Permission(str, Enum):
    PERMITTED = "permitted"
    PROHIBITED = "prohibited"
    RESTRICTED = "restricted"
    UNVERIFIED = "unverified"


@dataclass(frozen=True, slots=True)
class TermsEvidence:
    source_title: str
    source_url: str
    checked_on: date
    effective_from: date | None = None
    notes: str = ""

    def __post_init__(self) -> None:
        if not self.source_title.strip() or not self.source_url.startswith(("https://", "http://")):
            raise ValueError("terms evidence requires a title and http(s) source URL")


@dataclass(frozen=True, slots=True)
class BrokerRule:
    activity: str
    permission: Permission
    evidence: TermsEvidence | None = None
    conditions: tuple[str, ...] = ()
    max_age_days: int = 90

    def __post_init__(self) -> None:
        if not self.activity.strip() or self.max_age_days < 1:
            raise ValueError("activity and positive max_age_days are required")


@dataclass(frozen=True, slots=True)
class BrokerTermsProfile:
    broker_name: str
    legal_entity: str
    regulator: str
    account_type: str
    execution_model: str
    rules: Mapping[str, BrokerRule] = field(default_factory=dict)
    terms_version: str = "unverified"

    def __post_init__(self) -> None:
        for key in ("broker_name", "legal_entity", "account_type"):
            if not getattr(self, key).strip():
                raise ValueError(f"{key} is required")


@dataclass(frozen=True, slots=True)
class ComplianceDecision:
    allowed: bool
    permission: Permission
    reason: str
    evidence_url: str | None
    checked_on: date | None


def assess_activity(profile: BrokerTermsProfile, activity: str,
                    today: date | None = None) -> ComplianceDecision:
    """Fail closed when the rule is missing, stale, or lacks verifiable evidence."""
    from datetime import date as _date
    now = today or _date.today()
    rule = profile.rules.get(activity.casefold())
    if rule is None:
        return ComplianceDecision(False, Permission.UNVERIFIED,
                                  "No broker-specific rule recorded; activity is not approved.",
                                  None, None)
    evidence = rule.evidence
    if evidence is None:
        return ComplianceDecision(False, Permission.UNVERIFIED,
                                  "Rule has no source evidence; activity is not approved.", None, None)
    age = (now - evidence.checked_on).days
    if age < 0 or age > rule.max_age_days:
        return ComplianceDecision(False, Permission.UNVERIFIED,
                                  "Terms evidence is future-dated or stale; re-check current terms.",
                                  evidence.source_url, evidence.checked_on)
    if rule.permission != Permission.PERMITTED:
        return ComplianceDecision(False, rule.permission,
                                  "Broker rule does not affirmatively permit this activity. " +
                                  (rule.conditions[0] if rule.conditions else ""),
                                  evidence.source_url, evidence.checked_on)
    return ComplianceDecision(True, Permission.PERMITTED,
                              "Permitted by the currently recorded broker rule; conditions still apply.",
                              evidence.source_url, evidence.checked_on)


def arbitrage_gate(profile: BrokerTermsProfile, today: date | None = None) -> ComplianceDecision:
    """Arbitrage is blocked unless explicitly permitted for this exact profile."""
    return assess_activity(profile, "arbitrage", today)
