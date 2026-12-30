# M4.3 — PDCA Act: evidence-bound recovery proposals

The existing `SelfReengineeringPipeline.observe_pdca_check(store, plan_id,
check_id, actor=...)` now consumes a registered Check, not supplied metrics.
It re-evaluates the exact candidate and baseline receipts at the current UTC
time inside the existing telemetry SQLite transaction. If the underlying
evidence, comparison or status changed, the caller must obtain a new Check.
An old Check is never current market evidence.

| Check disposition | Proposed next work |
|---|---|
| Settlement window still open | Await settlement |
| Missing/unresolved/mismatched evidence | Recover evidence and reconcile |
| No candidate or baseline trades | Investigate recorded abstention/coverage |
| Insufficient closed sample | Extend research with newly preregistered development data |
| Descriptive threshold not met | Investigate underperformance |
| Descriptive threshold met | Independent statistical and economic validation required |

Every proposal is an immutable Act receipt in the same ledger; its Check
and Plan links, hashes and status are validated on reading. Repeated
observations of identical evidence at different review times share a single
action, and a changed evidence set may create a new historical action.
`TelemetryStore.pdca_actions(plan_id)` lists the durable recovery proposals,
including unresolved historical work; the list is not live status or proof
of resolved tasks. The existing self-improvement audit receives the proposal
once per pipeline instance. SQLite is local, not independent attestation.

No action chooses parameters, trains a model, reuses a holdout, approves or
promotes a challenger, changes risk policy or sends an order. A new experiment
needs a new frozen Plan and independent validation. The existing
self-reengineering validation and approval gates are unchanged. This is
the narrow receipt-to-recovery integration, not proof of statistical edge,
automated retraining, deployment readiness or an automatically dispatched
recovery worker. No actual broker execution was exercised.

The schema adds `pdca_actions`; the outstanding F30 backup/restore schema
qualification must cover it along with the existing Plan, Check and paper
receipt tables.
