# R3 / F47 — durable PDCA declared trial-family binding

The existing offline trial-family manifest and the persistent PDCA
Plan/Do/Check/Act ledger were separate. This increment binds the
exact declared candidate cohort identities to the existing verified
Check/Act without inventing continuous equity paths.

## Register

Use TelemetryStore.register_pdca_plan for every candidate and its
fixed baseline. Create a trial_family.make_plan with each trial
configuration hash set to the SHA portion of its exact PDCA plan ID
(not merely a strategy name). The baseline hash is the exact
reference plan ID's SHA portion. Candidate plans must reference that
same baseline, have identical comparable PDCA scope, development mode
(PAPER_SIMULATION or HISTORICAL_REPLAY), training/decision/settlement
windows, and the declared family dates must lie in the decision
window. Actual cost/risk and market receipt matching still use the
existing PDCA Check. Source/split/cost manifest hashes are caller
declarations, not independent data authentication.

TelemetryStore.register_pdca_trial_family atomically freezes the
local registration and unique membership indices **before any member's
cycle, decision or Check exists**. Existing bound plans cannot be
reassigned; repeated identical registration is idempotent. The
registration records actual local UTC receipt time and its digest.
One baseline belongs to one registered family; it is a comparator,
not an additional selected candidate. A development replay may have
historical decision timestamps, but family Check review time must
not predate actual registration. No forward-prospective cohorts are
accepted under this development-only manifest. This is not an
externally timestamped global optimization register.

## Check and Act

Unbound prior plans keep v1 Check/Act contracts. A bound candidate
produces v2 Check including all predeclared member IDs, their current
verified core Check status, attempt count and evidence key. The whole
family is reviewed within one SQLite transaction against the same
baseline, with a shared 20,000-cycle/decision bound; missing/failed/
unresolved/no-trade evidence remains visible and is never filled
with zero. Family status is either incomplete or all member Checks
descriptive, not statistically qualified. No daily equity returns,
DSR/PBO or inferential promotion are manufactured from sampled
trade outcomes. If own Check is descriptive but family incomplete,
Act proposes recovery of family evidence; other existing recovery
dispositions remain. Act re-evaluates the entire current family
and fails closed if another member changed after Check. A resealed
caller-supplied Check cannot bypass recomputation. The existing
self-improvement pipeline audits the proposal; no configuration,
weight, risk limit or execution permission changes.

## Recovery

Two additive tables are created together only on registration; legacy
v2 databases without a family keep their exact schema. The recovery
contract accepts the two new exact normalized fingerprints (with and
without fixture risk journal), preserves both tables/counts on staged
restore, rejects partial schema or a historical v2 Check with missing
registry. No hidden migration or broker reconciliation. Complete local
database removal/tampering cannot be independently attested: external
registration timestamps, immutable backing, daily account equity and
statistical evidence are still release gates.

Tests cover pre-evidence registration, idempotent concurrent writers,
duplicate/reassigned/unknown identities, stale and forged Check,
other-member changes, missing membership, noncandidate baseline,
backdated review, legacy compatibility and backup/recovery of actual
synthetic runtime receipts. Existing protected strategy and independent
risk governor unchanged.
