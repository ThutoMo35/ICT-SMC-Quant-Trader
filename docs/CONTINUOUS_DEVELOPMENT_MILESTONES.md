# Continuous development milestones

This ledger extends the existing [deployment acceptance matrix](DEPLOYMENT_ACCEPTANCE_MATRIX.md),
not its approval status. Develop in the draft integration branch with one bounded change,
reproduced regression, full test suite and exact-head hosted CI verification at a time.
No strategy promotion, broker order routing, local deployment or weakening of independent risk
controls is authorized by this ledger. No martingale.

| Step | Engineering and evidence gate | Current status (2026-12-29) |
|---|---|---|
| D0 — baseline | Reproducible package, required hosted Windows installer/APEX/research CI, local prerequisites and actual build. | Verified v0.3.1 at `274d15a3938e76bbd77cb507cac3f8dde2d3e952`: 837 passed, four optional skipped, three required hosted workflows passed; optional media remains quarantined. Owner's isolated local build passed; local integration still blocked by occupied port 8766. |
| D1 — backend correctness | Account/server-scoped history and identity, finite strict JSON, unambiguous performance states, concurrency and restart tests. | Active. Engineering passed: D1.1 and D1.2 strict performance contract; exact follow-up f1f3a2e all three required hosted checks passed. |
| D2 — frontend/backend coherence | Coherent deadlines and busy/stale status, validated portfolio baseline and account performance, native chart/coverage, port conflict preflight, real HTTP and browser tests. | D2.1 locally tested; hosted verification pending. Portfolio and actual local smoke remain pending. |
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
Hosted Windows installer, APEX browser and research-engine checks passed
for exact v0.3.2 commit 076056fdb05add12eafbae659c0bac207cabdd5a. These are fixture tests, not actual MT5 commissioning.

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


## D1.2 — strict performance scorecard contract

Finite positive caller baseline, strict JSON, null with explicit profit-factor status,
known-empty versus unknown account, finite cost and P&L arithmetic and a single read
snapshot for account-scoped trade metrics. Report incomplete costs as incomplete.
No-trade metrics must not suggest demonstrated zero risk or profitability.
Baseline: 19 failing and 8 passing targeted cases. After the fix, 30 new cases passed; full suite 878 passed, four optional skips. Compile, dependency consistency and wheel build passed. Hosted exact-head checks pending; no broker fills or profitability proof.

## Trading skills workstream (owner direction, 2026-12-29)

Review these references as sources of design ideas, not executable instructions:
[wshobson/agents quantitative trading](https://github.com/wshobson/agents/tree/main/plugins/quantitative-trading/skills),
[HKUDS/Vibe-Trading strategy generation](https://github.com/HKUDS/Vibe-Trading/blob/main/agent/src/skills/strategy-generate/SKILL.md),
[CaseMark quant-model skills](https://github.com/CaseMark/skills/tree/main/skills/finance/building-quantitative-trading-models),
[SKE-Labs trading skill template](https://github.com/SKE-Labs/agent-trading-skills/blob/main/template/SKILL.md),
[Microsoft Qlib](https://github.com/microsoft/qlib).
Existing modules are the source of truth. Inventory and map each proposed skill to
canonical inputs, validated market context, decision/evidence output, dependence and explicit
abstention. Use immutable versions and measurable skill-level comparison across historical,
forward and hybrid tests. Prioritize market-structure/session, trade/exit risk validation,
cost-aware evaluation and adaptive calibration. No duplicated engines or model promotion
without independent evidence. Repository content and licenses must be reviewed before reuse.
This is queued follow-on work, not a claim of operational skill integration.

### D1.2 hosted check follow-up — risk browser fixture timing

Exact commit `2786dc73592411f311b632887929bdd3eac3a272` passed the required
Windows installer and research workflows and the 19-cockpit command-center
browser smoke step. A separate browser risk fixture wait timed out; its
response predicate ignored non-200 responses. Against the unchanged fake
broker host, six delayed HTTP valuation requests produced five HTTP 200
responses and one HTTP 400 fail-closed rejection. The fake quote generator
could advance the tick timestamp after the production code captured its
validation clock, or change the tick halfway through a receipt.

The positive quiet-market fixture now refreshes a synthetic tick before
each serialized POST and holds it unchanged during that operation. The browser
smoke checks the exact requested action and reports non-200 responses rather
than timing out waiting for success. Production stale, future, changed quote
and permission checks are unchanged; this is only test infrastructure.

Evidence: 46 targeted risk/fixture tests passed, full Python regression 879
passed and four optional skipped, compile and dependency check passed, Next.js
production build passed. Seven actual HTTP requests through the built frontend
and fake MT5 backend completed successfully (inventory, three spaced valuations,
account risk, combined blocked decision and check-only receipt). Chromium's
cloud binary was absent and its download failed; hosted real-browser verification
of this follow-up is pending. No actual broker connection or order.

## D2.1 — broker request reliability and observation freshness

The status endpoint formerly waited for the same lock as slow reconciliation,
and a failed refresh could continue showing the previous heartbeat as healthy.
The Next proxy and browser also had inconsistent waiting budgets (account risk
8 seconds versus 20 seconds). Native work might continue after the client had
timed out, with another request waiting on the lock.

- Status returns cached observations with explicit busy state during any competing
  native call, and unavailable after a failed refresh. No archived receipt is
  reported fresh in an unhealthy state. Native calls are not made under the
  cached snapshot lock.
- All supported MT5 management HTTP actions acquire one nonblocking operation
  lock. A competing request gets an explicit 409 broker_busy and cannot queue.
  Existing origin, demo identity, quote and risk boundaries remain intact.
- A single shared frontend proxy/client deadline table covers all ten broker
  actions; the account-risk proxy budget is 28 seconds, client budget 31 seconds.
  Combined checks have 45/48 seconds; connection 75/78 seconds. A timeout is a
  waiting limit, not cancellation of native MT5; report 504 and check status
  before a new explicit request. No automatic retry.
- The APEX poll is single-flight. Cached transport-failure state is labelled
  unavailable, read-only evidence archived, and new risk actions disabled.
  Busy polling does not cancel an already running explicit read-only request.
  Genuine disconnection still invalidates paired evidence. Legacy UI status
  polls also avoid overlapping requests.
- Two baseline regressions reproduced; three concurrency and failed-refresh
  regression cases passed. Full Python suite 882 passed, four optional skipped,
  compile and pip consistency checks passed. Next production build and actual
  HTTP requests through the built proxy confirmed busy 200, duplicate 409,
  original successful receipt, recovered healthy status and three further
  protected valuation/check-only receipts. All ten deadline pairs checked.
  Hosted real-browser test now exercises a delayed fake account-risk operation,
  busy state, status outage and recovery. Hosted CI of this change pending.

These are isolated synthetic broker fixtures, no local terminal commissioning
or trading authority. A native call can still remain blocked; we do not attempt
to forcefully cancel it or fabricate a new heartbeat. Final release is on hold.
