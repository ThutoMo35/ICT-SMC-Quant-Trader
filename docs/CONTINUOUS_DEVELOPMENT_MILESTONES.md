# Continuous development milestones

This ledger extends the existing [deployment acceptance matrix](DEPLOYMENT_ACCEPTANCE_MATRIX.md),
not its approval status. Develop in the draft integration branch with one bounded change,
reproduced regression, full test suite and exact-head hosted CI verification at a time.
No strategy promotion, broker order routing, local deployment or weakening of independent risk
controls is authorized by this ledger. No martingale.

| Step | Engineering and evidence gate | Current status (2026-12-29) |
|---|---|---|
| D0 — baseline | Reproducible package, required hosted Windows installer/APEX/research CI, local prerequisites and actual build. | Verified v0.3.1 at `274d15a3938e76bbd77cb507cac3f8dde2d3e952`: 837 passed, four optional skipped, three required hosted workflows passed; optional media remains quarantined. Owner's isolated local build passed; local integration still blocked by occupied port 8766. |
| D1 — backend correctness | Account/server-scoped history and identity, finite strict JSON, unambiguous performance states, concurrency and restart tests. | Active. Scoped MT5 history regression implemented; local tests passed; exact-head hosted CI pending. Strict performance JSON/finite baselines remain open. |
| D2 — frontend/backend coherence | Coherent deadlines and busy/stale status, validated portfolio baseline and account performance, native chart/coverage, port conflict preflight, real HTTP and browser tests. | Partial. Actual local smoke test not yet passed. |
| D3 — source and broker readiness | Exact instrument/venue, six closed timeframes, UTC and gaps, quote freshness, cross-source discrepancies, news and session gates; native market service must actually return verified read-only evidence. | Partial; owner-side market service not yet observed running. |
| D4 — optimization and efficacy | Independently preregistered staged evaluation with purging/embargo, untouched final holdout, realistic costs, stress, adequate trade samples across regimes and robust risk metrics. | Not qualified; do not promote an unprofitable or unvalidated strategy. |
| D5 — lifecycle and reconciliation | End-to-end simulated decision/risk/reservation/entry/protection/exit/recovery tests, immutable receipts and attributable actual demo evidence; zero unauthorized exposure. | Partial; supported fixture and read-only paths are not actual system-generated broker fills or proven forward profits. |
| D6 — deployment approval | Signed installer/update, local authentication, authorized remote TLS, recovery, actual demo and forward results, independent approval. | **On hold at owner direction; do not deploy.** |

## D1.1 — MT5 account-specific history synchronization

The global 30-second throttle and ticket-only cache previously suppressed valid
closing deals after an account switch and could store history under a stale
cached account identity when the terminal changed account during the read.
The new synchronization uses the canonical hashed terminal/server/login key,
a monotonic 30-second per-account throttle, a bounded single-scope batch cache
and the existing persistent account-and-ticket unique event key. Verify the
explicitly paired demo scope and cached account currency before and after the
history call; discard the complete read on a detected scope change and
invalidate the local connection snapshot. Do not update snapshot telemetry
using mismatched currency or identity. Account switching, repeated tickets,
mode/currency changes, read failures, and persistent idempotence are
exercised with fixtures. The terminal API is not atomic; a switch away and
back between checks may be undetectable. Closing-deal telemetry remains
unattributed and incomplete-cost; no authority, verified demo lifecycle or
complete P&L is implied. Do not erase or reattribute earlier account rows.

Local D1.1 evidence: six failing targeted regressions reproduced on the baseline;
all eleven new scoped-history regression cases passed after the fix, including
the already-passing restart control. Related broker/telemetry tests: 25 passed.
Full Python suite: 848 passed, four optional skips; compile and pip check passed.
Hosted Windows installer, APEX browser and research-engine checks are pending
for the new draft commit. These are fixture tests, not actual MT5 commissioning.

## Continuous testing and comparison (cross-cutting D4/D5)

- Track historical backtest, frozen forward shadow, hybrid chronological
  replay-to-forward, simulated paper and verified attributable demo results as
  distinct evidence types. Manual or unknown account activity is not strategy P&L.
- Link by immutable run/decision identifiers, code/model/strategy and parameter
  versions, dataset/source and venue, instrument, timeframe, dates, session
  and regime, risk, fills, attributable costs and reconciliation status.
- Compare matched cohorts and cost assumptions; log unmatched, abstained,
  rejected, or missing observations. Do not use a sealed forward cohort
  to tune or backdate candidate results. Follow separate prospective controls.
- Require sample coverage, net expectancy, profit factor, drawdown, risk-adjusted
  ratios and uncertainty; record drift and expected versus realized
  execution differences. A metric without the underlying evidence is unknown.
- Actual terminal records are ingested read-only and account-scoped. No
  system attribution without matched order/deal IDs and complete costs.
  Use the existing canonical telemetry/attribution store rather than duplicating it.

Local and hosted evidence must be appended as verified; an implementation or a
commit alone does not pass a milestone.
