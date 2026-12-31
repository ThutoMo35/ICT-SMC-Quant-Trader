# M4.2 / D4.18 — evidence-bound PDCA Check

Plan/Do continues to use the existing UnifiedRuntime, telemetry, risk and
paper decision/coverage/entry/outcome contracts. The independently completed
D5.3 paper entry lifecycle is reused, not duplicated. Check is an explicit read/review
operation over those receipts, not another simulator or performance engine.

`TelemetryStore.check_pdca_plan(plan_id, as_of=UTC_timestamp)` verifies the
registered plan and bounded cohort receipts within one SQLite transaction.
The plan's frozen baseline_ref must be the SHA-256 portion of another
registered PDCA cohort ID. No supplied baseline P&L is accepted. Check
validates the actual content-addressed decisions, coverage links and
settled outcomes, exact ledger indexes and timestamps. The settlement
window, accounting units, model/risk scope, input bar hashes and paired
attempt clocks are binding; compare explicit fixed simulator friction,
cost and risk limits. The baseline can use a different strategy/model
but its relevant market/evidence/time and cost/risk scope must match.

Statuses separate waiting for settlement, absent evidence, incomplete or
late outcomes, no trades, missing baseline, scope mismatch, unmatched
attempts, unmatched closed trades and insufficient sample. Missing
outcomes and abstentions are not counted as losses/wins or zero-return
trades. Observed terminal expiry and cancellation are nonfills,
using the existing paper_entries reconciliation and summary; unlike unknown
entry or unsettled fill they do not count as unresolved or losses. Late
entry/exit events remain outside the frozen Check window. One descriptive comparison uses mean net simulation return on
entry equity (basis points), not realized fill-notional bps, and the
paired differential only over the same completed decision times; if
closed sets differ it declines comparison. The plan's minimum expectancy
and minimum closed counts are explicit thresholds, not statistical
power or independent economic qualification.

`TelemetryStore.pdca_checks(plan_id)` retrieves immutable, hash-verified
historical Check receipts. A repeated exact timestamp with unchanged
evidence is idempotent. If evidence changes, a new Check may record it;
old receipts remain historical observations, never silently overwritten
or asserted current. No future-dated Check or look-ahead to receipts
beyond the review timestamp. A late simulation outcome is not silently
included in the frozen settlement window. The local database is not
an independent broker attestation.

Even `descriptive_threshold_met` carries statistical_qualification=unverified,
actual_broker_fill_verified=false, execution_authorized=false and
promotion_authorized=false. Matching decision bars is not proof of a
shared post-entry quote path; the ledger lacks an independent full
account equity path, trial denominator, power and serial-dependence
adjustment. It cannot derive Sharpe/drawdown or margins from selected
episodes. These remain later statistical, market data and broker gates.
Act must propose a bounded new PDCA challenger or recovery item through
the existing self-improvement workflow, and never automatically approve,
deploy or bypass the governor.

The user-requested [deduplicated quant knowledge crosswalk](QUANT_KNOWLEDGE_CROSSWALK_2026-12-30.md)
maps SSRN and other institutional sources to existing R1–R7 workstreams
and criteria. It records source aliases, evidence limits and tests, not
implemented trading skills or a promise of performance.

Adjacent [trial-family accounting](TRIAL_FAMILY_ACCOUNTING.md) now
supports a locally frozen development family with every declared
attempt counted, including failures, and a shared-week paired review
when all dated receipts are present. This is not yet durably bound to
PDCA plan registration; Check and Act still leave statistical
qualification unverified and cannot promote a strategy.

Update v0.3.57: [durable PDCA family binding](PDCA_TRIAL_FAMILY_BINDING.md)
now links the exact declared local development cohort set before
evaluation, includes all member Check statuses and revalidates them
on Act. It does not infer daily equity or DSR/PBO from trade receipts.
