# Integrated PDCA milestone M4.1 / D4.17: Plan and Do

The existing central paper intelligence runtime already produces canonical
decision, cycle and outcome receipts, records them in TelemetryStore, and
feeds reconciled local outcomes to CaseMemory and continuous_learning.
This increment binds a preregistered PDCA hypothesis to those same receipts;
it is not another runtime or order authority.

## Plan

`pdca.make_plan` seals a versioned configuration, coverage policy, source and
model identity, exact strategy/account/market/session/regime/side/horizon/
currency scope, training cutoff, decision and settlement windows, immutable
baseline reference and positive acceptance thresholds. A unique
`pdca-<sha256>` identity is the ordinary UnifiedRuntime cohort ID.
`TelemetryStore.register_pdca_plan` records canonical plan JSON with the
registration timestamp; repeat registration is idempotent. Prospective
and hybrid-forward plans must be registered before their decision window.
Historical replay remains labelled historical: local registration is not
independent evidence that data was unseen.

## Do

Instantiate the existing UnifiedRuntime with the plan ID as cohort_id and
a durable TelemetryStore. Unregistered or corrupted plans, wrong runtime
identity, altered policy, model, cutoff, decision window or scope are
rejected. The runtime checks the full coverage profile before forecast;
a proposed decision also undergoes exact configuration/model/time checks
before the independent risk book can reserve a simulated intent. The
ledger repeats checks at ingestion and readback. Ordinary legacy cohorts
remain unchanged. Valid abstentions are recorded separately from accepted
decisions and settled positions; no trade is not a loss, and unresolved
outcomes cannot count as closed. Settlement continues to use observed
bid/ask quotes and the existing governor; local provenance is not a real
broker fill or external attestation.

## Check and Act remain separate next increments

Do not interpret plan registration, accepted paper intent, or one outcome
as performance qualification. Check must bind full in-window closed
outcomes, compare a validated baseline with exactly comparable scope,
ensure sample sufficiency, uncertainty/cost/drawdown discipline, and persist
a reproducible decision even for insufficient evidence. Act can then
emit a bounded improvement/recovery proposal into the existing
self_improvement pipeline; no approval, promotion or live broker action
is implied. A cohort identity alone does not prove the external artifact,
independent holdout, or broker feed. These remain gate criteria.

Tests: `tests/test_pdca_plan_do.py` exercises the actual paper runtime,
durability and restart, plan mutation and missing registration,
invalid thresholds, changed model/policy, no-setup evidence, frozen
window and independent risk, expired prospective registration, and
corrupted readback. All use synthetic fixtures, not claimed profitability.
