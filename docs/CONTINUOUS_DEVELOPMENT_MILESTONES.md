# Continuous development milestones

This ledger extends the existing [deployment acceptance matrix](DEPLOYMENT_ACCEPTANCE_MATRIX.md),
not its approval status. Develop in the draft integration branch with one bounded change,
reproduced regression, full test suite and exact-head hosted CI verification at a time.
No strategy promotion, broker order routing, local deployment or weakening of independent risk
controls is authorized by this ledger. No martingale.

| Step | Engineering and evidence gate | Current status (2026-12-29) |
|---|---|---|
| D0 — baseline | Reproducible package, required hosted Windows installer/APEX/research CI, local prerequisites and actual build. | Verified v0.3.1 at `274d15a3938e76bbd77cb507cac3f8dde2d3e952`: 837 passed, four optional skipped, three required hosted workflows passed; optional media remains quarantined. Owner's isolated local build passed; local integration still blocked by occupied port 8766. |
| D1 — backend correctness | Account/server-scoped history and identity, finite strict JSON, unambiguous performance states, concurrency and restart tests. | Engineering passed: D1.1 and D1.2 strict performance contract; exact follow-up f1f3a2e all three required hosted checks passed. |
| D2 — frontend/backend coherence | Coherent deadlines and busy/stale status, validated portfolio baseline and account performance, native chart/coverage, port conflict preflight, real HTTP and browser tests. | D2.1 exact v0.3.4 hosted required checks passed. D2.2 exact c595f4f required hosted checks passed. D2.3 exact 664447d required hosted checks passed. D2.4 exact 968380b required hosted checks passed. Owner-side live runtime smoke remains open. |
| D3 — source and broker readiness | Exact instrument/venue, six closed timeframes, UTC and gaps, quote freshness, cross-source discrepancies, news and session gates; native market service must actually return verified read-only evidence. | D3.1 exact f245074 required hosted CI passed. Owner-side market service not yet observed running; continue independent engineering. |
| D4 — optimization and efficacy | Independently preregistered staged evaluation with purging/embargo, untouched final holdout, realistic costs, stress, adequate trade samples across regimes and robust risk metrics. | Not qualified; do not promote an unprofitable or unvalidated strategy. |
| D5 — lifecycle and reconciliation | End-to-end simulated decision/risk/reservation/entry/protection/exit/recovery tests, immutable receipts and attributable actual demo evidence; zero unauthorized exposure. | Partial; observed MT5 episode reconciliation exact 94fb749 hosted passed. Paper receipt mapping locally tested; actual broker attribution and forward profitability unverified. |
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

## D2.2 — account-specific performance in Portfolio

The Portfolio cockpit previously only showed telemetry counts; the backend
performance endpoint had no connected frontend request. The new read-only
account chooser enumerates pseudonymous account scopes from actual persistent
snapshots and closed records (including trade-only accounts), with platform,
currency, observed time and record count. It never exposes login/server or raw
deal data. At most the latest 100 accounts are listed, with total count shown.

The user must choose an account and enter a finite positive starting equity
in the same account currency. Mixed or unknown currencies are rejected;
switching accounts clears the supplied baseline and result. All reported
records, unattributed-only, or an exact reported strategy tag may be selected.
The fixed local frontend proxy validates the expected account, baseline,
filter, numeric result and evidence statuses; changes to the request scope
invalidate any pending/displayed result. There is no order or verified strategy
attribution authority.

The report gives closing-record time range, sample count, win/loss/breakeven,
gross and partial-cost net P&L, costs, profit factor and its undefined reason,
expectancy, average win/loss, closed-record drawdown and nonannualized
trade-sample Sharpe. Reported tags are separated from unattributed records,
without asserting they are system-generated. Observed closing records may be
partial closing deals; there is no cashflow-complete equity history. Do not
infer account return, annualized risk-adjusted ratios, Kelly or true strategy
profitability. Missing data is explicitly unavailable, not zero.

Historical seconds with UTC offsets are normalized before sorting and the
reported history interval is UTC; timezone-missing records invalidate the
performance calculation instead of distorting drawdown. Incomplete costs
retain their existing evidence status. Unknown accounts return 404, known empty
accounts return explicit NO_TRADE_DATA, and ambiguous/nonfinite baselines are
rejected. No trades, no losing records and losses-only remain distinct.

Evidence: three failing baseline tests reproduced; six new backend cases
cover account isolation, trade-only/empty/mixed, reported tag counts, chronology,
unknown currency and duplicate parameters. Full Python suite 888 passed, four
optional skipped, compile, package consistency and wheel build passed. Next
production build passed. Actual built Next proxy against seeded FAKE broker
telemetry returned three account choices, 15.50 USD reported net of two partial
cost winning records, 11.00 USD for unattributed-only, and explicit NO_TRADE_DATA
for the known empty account. Mixed and unknown account or invalid baseline
requests rejected. Hosted browser assertions exercise explicit baseline,
account/filter switching, zero/undefined/mixed evidence; exact CI pending.

This fixture is not actual demo strategy P&L. Continuous matched historical,
forward/hybrid and attributable broker scorecard work remains ongoing. No live
orders or deployment authorized.


## D2.3 — fixed loopback launch preflight and instance readiness

The old desktop path constructed broker state before checking port availability,
and a competing listener on 8766 could respond HTTP 200 while the new frontend
was still starting. Three baseline fixtures reproduced attempted state creation
when either or both ports were already occupied. The new read-only port
diagnostic checks both fixed IPv4 loopback bind addresses before creating
state or starting a child. Windows uses exclusive binding and a best-effort,
five-second local PID/process inspection when a port is unavailable. No existing
process is terminated, reused or reconfigured. The desktop backend independently
claims its own port before state creation; if the frontend loses a bind race,
the supervised launch cannot accept a generic old HTTP 200. Its own randomly
generated instance marker must be returned by the actual status proxy while
the child is running. The marker is a readiness correlation mechanism, not
authentication. The GUI retains a meaningful launch error instead of discarding
it on failure.

Evidence: seven new regression cases, including three real collision tests
(backend alone, frontend alone, both), three real HTTP readiness cases and
the diagnostic free/conflict control; 28 related installer/port tests passed.
Full Python suite 895 passed, four optional skips; compile and pip check,
wheel build and Next production build passed. Real isolated backend and built
Next started through the actual desktop host, returned HTTP 200 with the
matching marker, and shut down both ports cleanly with a simulated WebView
window. Hosted Windows regression and APEX marker/browser verification
remain pending. This does not replace the owner's actual Windows/MT5 smoke
test, is not a deployment approval and does not authorize orders.

D2.2 hosted results for exact c595f4f8df5151ba2b07d19ee521adc61c20b972:
[APEX](https://github.com/ThutoMo35/ICT-SMC-Quant-Trader/actions/runs/52516832555),
[Windows installer](https://github.com/ThutoMo35/ICT-SMC-Quant-Trader/actions/runs/52516832496)
and [research CI](https://github.com/ThutoMo35/ICT-SMC-Quant-Trader/actions/runs/52516832477)
passed. Separate quarantined media audit failed its dependency gate and remains
excluded. The owner's original local build passed but its smoke test was
blocked by 8766. The new code does not change the owner's installation.

### D4/D5 skill backlog — closed trade episode reconciliation

Implement in the existing canonical telemetry/attribution path. Preserve
closing-deal metrics as such; a position partially exited at +30 and -10
with total complete commissions of -4 is one +16 completed episode, not
two independent trades. MT5 netting reversals may reuse a position ID; do not
merge the closed episode and new opening exposure or guess ambiguous cost
allocation. Missing opening history, missing costs, manual or unknown
activity and absent decision-order-deal linkage must remain incomplete or
unmatched. Compare frozen matched historical, forward and broker evidence
without training from the sealed cohorts. See [MetaQuotes position
properties](https://www.mql5.com/en/docs/constants/tradingconstants/positionproperties)
and [deal properties](https://www.mql5.com/en/docs/constants/tradingconstants/dealproperties).
This is a queued original skill, not already integrated.

### D2.3 hosted check follow-up — process-owner diagnostic fixture

Exact draft `d691366bbd737896fc53095d7613c47b0ffaf7a0` passed
[APEX Windows integration](https://github.com/ThutoMo35/ICT-SMC-Quant-Trader/actions/runs/52527368151),
including the frontend-instance marker and all three browser smoke steps, and
[research CI](https://github.com/ThutoMo35/ICT-SMC-Quant-Trader/actions/runs/52527368116).
The [Windows installer regression](https://github.com/ThutoMo35/ICT-SMC-Quant-Trader/actions/runs/52527368033)
passed default dependency audit but failed three collision fixtures: the
test patched the globally shared subprocess.Popen, incorrectly intercepting
the permitted read-only PowerShell ownership lookup. It had already reached
the blocked-port branch. Reproduced all three failures locally by making the
diagnostic use a real harmless child. The fixture now patches only the host's
subprocess reference: any attempted APEX child or broker state still fails
the test, while the diagnostic is permitted. Four extra cases exercise the
bounded read-only owner lookup's success, timeout, unsuccessful exit and
missing executable. Production code and UI build inputs are unchanged.

Local result: 32 installer/port tests passed; full regression 899 passed,
four optional skipped; compile, pip check and wheel build passed. Existing
exact production source browser/build evidence retained; hosted verification
of these stronger fixtures pending. Optional media remains quarantined.


## D2.4 — exact native market archive chart

D2.3 follow-up exact `664447dc5623af87ce70358ebe857f51d06a9442` passed
[Windows installer](https://github.com/ThutoMo35/ICT-SMC-Quant-Trader/actions/runs/52536134529),
[APEX](https://github.com/ThutoMo35/ICT-SMC-Quant-Trader/actions/runs/52536134275),
and [research CI](https://github.com/ThutoMo35/ICT-SMC-Quant-Trader/actions/runs/52536134215).
Optional media is still excluded. No owner-side startup inferred.

The old chart always returned bundled BTCUSDT, even with an explicit native
symbol or timeframe request. Ten baseline HTTP regressions reproduced this
false fallback. The chart now exposes the existing bounded, read-only
consumed-receipt validator for the exact selected native symbol and timeframe,
sharing the validation path with the redacted archive summary. It checks
receipt hash, server/login scope before and after review, historical clock
and closed OHLC fields; corrupted receipts or conflicting latest timestamps
fail closed. Missing or other-scope series return 404, malformed requests
400, invalid/unavailable archives 503. There is no implicit BTC substitution.
The newest exact observation is used without combining older bars; at most
192 candles displayed (full receipt coverage counts retained). Archive reads
do not write challenges, contact the broker, or expose raw account identity,
quote values, path, token or nonce.

The APEX selector explicitly separates bundled historical BTCUSDT from local
MT5 demo archive and offers only recorded native series. The Next proxy
validates and projects requested symbol/timeframe, finite OHLC, bounds,
chronology and evidence semantics; no unknown fields are forwarded. Changing
source or selection clears the previous chart, and late responses cannot
overwrite the new selection. Selected native candles show receipt digest,
archived observation UTC, age at review, requested/observed count, gaps and
historical quote status. Raw broker candle timestamps are explicitly **not
UTC**; native volume is tick volume, not exchange-traded volume. No current
quote freshness, UTC mapping, strategy eligibility, derived premium/discount
zones, or order authority is asserted. The original bundled chart retains
its clearly historical BTCUSDT/timeframe and existing confirmed PD ranges.

Local evidence: full suite 912 passed, four optional skipped; newest-receipt
selection added afterward and independently passed (14 new chart regressions
in total). Compile, pip check, wheel v0.3.7 and production Next build passed.
Real built Next proxy and isolated native receipt fixture returned a three-bar
partial XAUUSD H1 chart, exact receipt and raw timestamps, 192 bundled BTCUSDT
bars, and rejected absent series, duplicate parameters, client path and unknown
source. Hosted browser test now exercises native selection, partial coverage,
no BTC fallback, outage clearing and recovery. Exact hosted CI pending.
Owner's new MT5 market service is not observed running; this adds a working
view of eligible archive receipts, not a live feed or deployment approval.


## D3.1 — causal precision-entry and opening-range skill

D2.4 exact `968380b7a22bb94c00dc1fd3fa6200a3abec91e5` passed
[APEX Windows integration](https://github.com/ThutoMo35/ICT-SMC-Quant-Trader/actions/runs/52547570274),
[Windows installer](https://github.com/ThutoMo35/ICT-SMC-Quant-Trader/actions/runs/52547570202)
and [research CI](https://github.com/ThutoMo35/ICT-SMC-Quant-Trader/actions/runs/52547570279).
Separate media dependency audit remains quarantined. Owner-side smoke and
native feed commissioning are still blocked by unavailable local evidence.

**Executable original skill:** `ict_smc.precision_entry`, version
`precision-entry-shadow-v2`, in the existing canonical
`structure_context.precision_entry_context` (no duplicate scanner).
The skill consumes matching closed D1/H4/H1/M30/M15 and M1 bars,
actual UTC receipt times, confirmed structural alignment and the active
opening-range bias. Returns version, status, reason, M1 detected candidates,
each higher-frame/session dependency's receipt time, the maximum context
availability, actual trigger availability, and no execution authority.
`UnifiedRuntime.cycle(require_precision_entry=True)` already invokes this
skill before any forecast or reservation. Other hard risk and model gates
remain independent. The baseline ICT/SMC scanner and frozen
`forward-daily-controls-v1` protocol are unchanged.

Defect: the top-down observation previously used the last candle by event
time as the evidence receipt, although the structure used a full 41-bar
window. The opening-range output used the opening candles' receipt to
timestamp later sweeps or acceptance. The precision gate only compared
the latest M1 receipt with the latest M15 receipt. That could retroactively
qualify a trigger candle that had already opened before higher-frame
context arrived. The new version timestamps the actual dependencies; range
formation and a directional bias have distinct receipt times. Require
all D1/H4/H1/M30/M15 structural dependencies AND directional session
observations by the M1 candle's open. Record the M1 trigger's actual latest
dependency receipt separately. Missing or future receipt metadata and
conflicts abstain. A single bulk history retrieved now cannot establish
earlier real-time confirmations; an ongoing point-in-time feed must observe
the dependencies before a later M1 trigger. This is conservative and is not
evidence of a profitable strategy.

Test inspiration: causal sliced-input verification described by
[Freqtrade lookahead analysis](https://www.freqtrade.io/en/stable/lookahead-analysis/),
adapted to original closed-bar contracts rather than importing an engine.
Actual isolated synthetic baseline versus fixed comparison: six delayed
receipt scenarios (D1, H4, H1, M30, prior M15 and latest M15) falsely passed
shadow alignment before; all six now abstain. A valid ordered multi-frame
fixture still aligns, late M1 history is dated honestly, and appended future
candles do not change the decision. Runtime integration fixture verifies no
adapter call, forecast, reservation or hypothetical order on late evidence.
Eleven new causal tests passed, nine baseline regressions reproduced with
the future-suffix control already passing. Full regression: 924 passed,
four optional skips. Compile, dependency consistency and v0.3.8 wheel
build passed. UI source unchanged; exact hosted checks pending.

Remaining skill enhancements: validate source/bar identity and receipt
lineage without silently blending conventions, reconcile complete trade
episodes and attributable costs in canonical telemetry, then evaluate
independent held-out performance, not a red/green count as trading efficacy.


## D4/D5 cross-cutting skill — observed MT5 trade episodes

D3.1 exact `f245074bd3637f4d8d08c3730c87299b4488ea1c` passed
[APEX](https://github.com/ThutoMo35/ICT-SMC-Quant-Trader/actions/runs/52560205812),
[Windows installer](https://github.com/ThutoMo35/ICT-SMC-Quant-Trader/actions/runs/52560205693),
and [research CI](https://github.com/ThutoMo35/ICT-SMC-Quant-Trader/actions/runs/52560205687).
Native feed commissioning remains unavailable on the owner's PC; continue
independent read-only scorecard engineering rather than assert a live data gate.

**Executable skill:** `ict_smc.mt5_episode_reconciliation`, version
`mt5-observed-episodes-v1`. Uses the very same account-verified 30-day
`history_deals_get` batch as the existing MT5 history sync, including
opening deals. No extra broker calls, orders, manual attribution, or separate
database. The canonical telemetry SQLite store appends changed immutable
review input digests and private episode lineage; identical consecutive
input is idempotent, account and currency scoped. It never rewrites
existing closing-record history or scores an incomplete batch as a
full account. Reviews are dated archived observations, not current liquidity.

The observed first opening must be an IN deal whose order matches the MT5
position identifier, with exact symbol, valid millisecond clock, and
positive finite volume. Additional opens and partial closes must reconcile
volume from observed open exposure to flat. Deal ticket duplicates are
deduplicated; conflicting tickets, ambiguous ordering, missing original
opening, symbol mismatch or overclose invalidate the affected position.
Reversals (INOUT) may reuse position identifiers, but close the old episode
and open the opposite remainder as two distinct episodes. Combined reversal
costs and close-by allocations are not guessed; those affected episodes
are unscored. Missing broker profit, commission, swap or fee components
are unscored, not zero. Separate financial adjustments are reported as
nontrade records, not allocated to the sample. This reconstructs an observed
subset only, and cannot prove that a broker supplied complete history or
that a particular deal was generated by the trading system.
See [MetaQuotes position properties](https://www.mql5.com/en/docs/constants/tradingconstants/positionproperties)
and [deal properties](https://www.mql5.com/en/docs/constants/tradingconstants/dealproperties).

Existing account-specific performance API and Portfolio expose a separately
labeled latest observed episode review: exact historical window, counts of
closed/scored/unscored/open/unmatched and nontrade/invalid, gross and net
reported components, win/loss/breakeven, profit factor with explicit undefined
state and expectancy. All metrics null if no scorable episodes. No raw
tickets/position/account details in the public projection. Reported strategy
filters do not receive an episode scorecard without verified attribution.
We do not infer strategy ROI, true transaction costs, broker fill lineage,
complete equity or annualized ratios from this sample.

Test evidence: three failing baseline integration cases; fifteen new
regressions passed, including actual existing sync → SQLite → performance
path, a $30 and -$10 pair of partial exits with total commissions -$4
reconstructed as one winning +$16 episode, and a closed long/new short
reversal both unscored. Tests cover opening gaps, duplicate/conflicting
tickets, costs, close-by, open episodes, unallocated cash events,
wrong side/symbol/volume/time, same-millisecond ambiguity, account switching,
restart idempotence and scope-change rejection. Full suite 939 passed,
four optional skips; compile, pip check and v0.3.9 wheel passed. Production
Next build passed. Actual HTTP through built Next and fake MT5 fixture
returned historical closing-record net $15.50 (two records) and independently
reconstructed one episode with reported net $13.50 including opening costs;
tag filter, invalid equity and empty-account cases passed. Hosted browser
checks now exercise the separate episode view; exact-head CI pending.
These are synthetic engineering fixtures, not observed real broker wins.
The frozen forward controls, protected scanner and independent risk governor
are unchanged. Next: evidence-bound attribution and matching historical,
hybrid, forward/paper and observed broker outcomes, with complete cost
coverage. Final deployment remains held.


## D4/D5 cross-cutting skill — evidence-bound paper outcome attribution

Exact v0.3.9 `94fb7490330936ce8cb50780bad473fb23911459` passed
[APEX](https://github.com/ThutoMo35/ICT-SMC-Quant-Trader/actions/runs/52571495347),
[Windows installer](https://github.com/ThutoMo35/ICT-SMC-Quant-Trader/actions/runs/52571495436)
and [research CI](https://github.com/ThutoMo35/ICT-SMC-Quant-Trader/actions/runs/52571495372).
Optional media remains excluded.

Defect: the paper runtime previously used its caller-supplied strategy-version
string as the model version, always labeled outcomes ICT/SMC, and retrieved
case history before observing the actual model ensemble. A changed model
version, training cutoff or cost policy reused old cases and pooled returns
as if homogeneous. The strengthened canonical `UnifiedRuntime` now
identifies the actual declared model IDs/versions/training cutoffs and
scope-specific policy, scanner and Python source-tree fingerprint. It
retrieves matured history only after valid numeric model evidence is known.
The existing exact case-memory filter and shadow learning grouping separate
strategy rule, model identity, configuration, session, regime, side,
horizon, account scope, simulation mode and cohort. Historical OHLC screening
still functions; no past receipt is relabeled or regenerated.

A successfully reserved **paper** decision now carries a canonical
SHA-256 receipt bound to its actual simulator intent. The receipt includes
setup, strategy/version, declared model members and timestamps, expected
conservative net bound, asset/venue/timeframe/session, primary input
candles hash, source-ID coverage, context-evidence hash, advisory event IDs,
private account pseudonym, input receipt time, proposal terms, risk settings,
protection and simulator cost assumptions. Full model artifacts and broker
fills are not independently verified. The Python source-tree fingerprint
is not a claimed Git commit or complete reproducible model environment.
Evaluation mode/cohort metadata is caller-declared for non-routing
simulations; default PAPER_SIMULATION does not claim a prospective cohort.

The resolved outcome receipt is bound to the decision hash and real
simulator fill/exit events, with recorded entry/exit prices, reason, gross
and net cash P&L, fixed simulation costs, fill-notional bps and entry-equity
return, initial cash risk and favorable/adverse excursion. It does not
assert calibrated expected-realized forecast error: a protective exit
need not share the original fixed forecast horizon. Missing/unmatched
evidence is counted and never becomes a learning label or interrupts
an already settled protective exit. Independent reservation/risk logic
and the protected scanner remain unchanged.

Evidence: three failing baseline attribution regressions, with unchanged
identity positive control passing. New scenarios prove model version and
training cutoff separation, cost and protection-policy separation,
standalone CRT rule separation, cohort/mode isolation, immutable receipt
hashes, actual simulation gross/net linkage, no invented outcome for killed
or expired orders, and no interference with protection when attribution is
missing. Full suite 950 passed, four optional skipped; two further targeted
cases passed separately (13 new cases altogether). Compile, dependency
consistency and v0.3.10 wheel passed. UI source unchanged; exact hosted
verification pending. No actual broker orders or genuine profitable
forward evidence.

Current receipts are immutable **in-memory** runtime outputs, not a
restart-surviving experiment ledger. Next bounded step is to persist them
in canonical telemetry with idempotent linkage, then implement matched
historical/forward/hybrid comparison using compatible version, time,
currency, costs, horizon and evidence mode. Do not convert manual or
unattributed MT5 episode receipts to strategy evidence. Do not use sealed
forward controls for training. Final deployment remains on hold.

## D4.5 — effective model error breadth (hosted verified)

Exact v0.3.21 `0a78e61f976429291ece32499e40ff14d73b9fb0`:
1,025 local tests passed, four optional skips; required
[APEX](https://github.com/ThutoMo35/ICT-SMC-Quant-Trader/actions/runs/52699784076),
[Windows installer](https://github.com/ThutoMo35/ICT-SMC-Quant-Trader/actions/runs/52699784054),
and [research engine](https://github.com/ThutoMo35/ICT-SMC-Quant-Trader/actions/runs/52699784058)
all passed. Optional media remains quarantined. Forecast-error breadth is
not a portfolio return covariance or actual demonstrated diversification.

## D4.6 — empirical tail risk and closure scorecard (v0.3.22)

The existing historical expected-shortfall calculation averaged the worst
ceiling of the tail sample count. In particular, 20 observations at 95%
confidence had a floating-point tail mass of 1.0000000000000009, so a
20% loss and a 1% loss were averaged to 10.5% instead of the correct 20%.
For 30 observations at 95%, exactly 1.5 observations belong to the tail,
not two equally weighted observations. VaR now uses the empirical inverse
CDF; expected shortfall (CVaR) uses fractional boundary weighting, with
signed losses averaged before flooring the final reported risk at zero.
Invalid, nonnumeric, boolean and nonfinite inputs are rejected explicitly.
The standalone estimate is descriptive even for small samples and reports
its empirical tail mass.

The canonical closed-replay metrics used by historical and hybrid research
now additionally expose 95% VaR and expected shortfall on the net
closed-trade simple-return proxy, with explicit tail mass, unit and
availability status. Like the existing CDaR diagnostic, the report needs
20–5,000 closures; outside this range it is null, never silently downsampled.
One tail observation is still not robust evidence or a confidence interval.
This is distinct from intra-trade or account mark-to-market exposure,
portfolio covariance, or future loss forecasts. Existing sealed receipts,
risk authorization and protected strategies are unchanged.

Four targeted baseline tests failed (tail arithmetic, signed fractional
weighting, strict input validation, missing closure scorecard fields); all
pass after implementation. Ties, total loss and tiny positive empirical
tail masses also covered. Hosted CI pending; no strategy promotion.

Local verification: 1,030 passed, four optional skipped; compile,
dependency consistency and v0.3.22 wheel build passed. Wheel SHA-256:
`8527a6649b6e047bfbfae906543c35adec3bbfaadbb1503cd9abfba019e594ea`.

Exact v0.3.22 `815b413006a4add5ed3c876732d740b65002c567` subsequently
passed [APEX](https://github.com/ThutoMo35/ICT-SMC-Quant-Trader/actions/runs/52708154128),
[Windows installer](https://github.com/ThutoMo35/ICT-SMC-Quant-Trader/actions/runs/52708154230)
and [research engine](https://github.com/ThutoMo35/ICT-SMC-Quant-Trader/actions/runs/52708154191).
Optional media remains quarantined.

## D4.7 — covariance and comovement stress of aligned strategy proxies

The canonical selection-bias report previously assessed trial Sharpe and
CSCV ranks but did not quantify the risk of multiple strategy paths moving
together. This bounded diagnostic consumes the same aligned, named daily
closed-return proxy paths (30–5,000 days; at most 128 paths). It uses fixed
equal weights, no optimization, no selection of winning paths, and no
replacement of missing data. The selection report rejects Boolean,
nonnumeric, nonfinite or unsupported extreme returns.

Sample portfolio variance is w'Σw, measured from the weighted series.
The diagonal target keeps sample variances and removes covariance.
Report the fixed 25% diagonal-shrink covariance blend and separately
the 50% blend toward the perfect-positive-comovement covariance target,
which preserves each marginal variance. Also report the all-positive
limit, and empirical VaR/ES of the *observed* equal-weight proxy using the
corrected D4.6 estimator. These scenarios are volatility diagnostics;
a stressed covariance alone does not determine a tail distribution.
Diagonal shrinkage can reduce measured risk for correlated paths and
must not be treated as a conservative bound. No covariance inversion,
leverage, candidate sizing or authorization is performed.

Identical strategies retain their individual sample volatility even
when counted as two paths. Exactly opposing paths cancel on the observed
sample, but the 50% comovement stress restores about 70.7% of the same
individual volatility. Orthogonal controlled paths match the diagonal
variance; all-constant paths are unqualified, partial constant paths
explicitly listed. Bounds return null rather than downsampling or fitting
a selected subset.

The existing session/pair matrix calls this report with unrestricted,
training-only strategy paths at its fixed 12 bps cost assumption, and now
records the instrument, venue, period and funding exclusion in the nested
stress receipt. A synthetic integration test proves appending later
holdout candles does not change that receipt. Existing closure proxies
do not prove complete market coverage; missing market data and no-trade
days can be indistinguishable, and costs are not fully broker-calibrated.
No claims of actual portfolio NAV, diversification, forward profits, or
independent model skill are made. Actual synchronized broker or eligible
out-of-sample net mark-to-market paths remain required for those claims.

Five red baseline regressions reproduced; fixed duplicate/opposite/
orthogonal covariance behavior, insufficient or constant samples, and
invalid inputs. Further scope invariance and diagnostic bounds tests.
Existing selection-bias acceptance remains unchanged; no broker orders,
deployment, or use of sealed forward receipts.

Local v0.3.23 verification: 1,037 passed, four optional skipped; compile,
dependency consistency and wheel passed. Wheel SHA-256
`bd9a7a40d75387a7bd88031071b6a6f90bce31653efbc3b770d720dad659d58b`.
Exact hosted checks pending.

Exact v0.3.23 `6463d3ec8c4a665aba7cbc2bd1d5b47b024a47a5`
subsequently passed [APEX](https://github.com/ThutoMo35/ICT-SMC-Quant-Trader/actions/runs/52717778260),
[Windows installer](https://github.com/ThutoMo35/ICT-SMC-Quant-Trader/actions/runs/52717778299)
and [research engine](https://github.com/ThutoMo35/ICT-SMC-Quant-Trader/actions/runs/52717778399).
Optional media remains quarantined.

## D4.8 — conservative net expectancy and Kelly sensitivity

Existing replay quarter-Kelly diagnostics used average net wins/losses
and conditional nonflat win probability. A historical positive point
estimate could be entirely dependent on a single exceptional week. The
canonical closure scorecard now additionally reports a deterministic
weekly-block sensitivity diagnostic, propagated into the session/pair
matrix. It does not alter legacy point estimates, strategy qualification
or the independent risk governor.

Group actual closed proxy returns by ISO UTC calendar week. Require at
least eight active weeks, sufficient calendar/trade samples under the
existing policy, 30 or more nonflat observations (or stricter configured
minimum), and both wins and losses remaining after deleting **each** week.
Use all closures including flats for net simple-return expectancy; use
only nonflat trades for the binary average-payoff Kelly estimate. Bound
the diagnostic at 5,000 closures; no downsampling. For each metric take
the minimum of the full estimate, all delete-one-week estimates, and the
full estimate minus two delete-block jackknife dispersion units. This
is a sensitivity penalty, **not a statistical confidence interval**:
different block sizes, dependence, regime shifts, missing coverage and
realized closure proxy effects remain unmodeled. Report the lower
expectancy and raw Kelly separately, with explicit missing/fragile status.
When both lower values are positive, take quarter of lower Kelly capped
by the existing point fraction and configured cap (maximum 0.5%); otherwise
the diagnostic fraction is zero. This is not a risk budget or sizing
authorization, and does not establish an optimal or safe fraction.

Controlled eight-week fixtures: repeated +2%/-1% trades yield +0.5%
net expectancy and an unchanged positive sensitivity estimate. A single
strong week with seven negative-expectancy weeks still produces positive
pooled net expectancy and capped point Kelly; the new diagnostic returns
zero after stress. A sample where deleting one week removes all wins is
unqualified, as are many closures concentrated in fewer than eight
weeks. Flat outcomes and minimum post-deletion count tested; the
session/pair cost-adjusted scorecard retains both distinct estimates.
Four baseline red cases reproduced; no orders, promotion, training on
sealed forward outcomes or actual profitability claimed.

Local v0.3.24 verification: 1,043 passed, four optional skipped; compile,
dependency consistency and wheel passed. Wheel SHA-256
`ea558bc8654fb0d112c35bd812c7e186fbc5c1d91096c7e5ab6de31461c0d5b5`.
Exact hosted checks pending.

Exact v0.3.24 `408826e3bb5b27f47de526f6e73f49634b3aa7e5` subsequently
passed [APEX](https://github.com/ThutoMo35/ICT-SMC-Quant-Trader/actions/runs/52727137532),
[Windows installer](https://github.com/ThutoMo35/ICT-SMC-Quant-Trader/actions/runs/52727137442)
and [research engine](https://github.com/ThutoMo35/ICT-SMC-Quant-Trader/actions/runs/52727137456).
Optional media remains quarantined.

## D4.9 — resolved-label reliability versus model entropy

The previous nested model development receipt reported Brier and log-loss,
and the separate uncertainty diagnostics measured entropy, but no fixed-bin
reliability table connected forecast confidence to resolved outcomes in
the nested outer folds. Also, the original positive-class binary ECE and
Brier accepted Boolean probabilities and floating/Boolean labels.
Centralize strict finite real probabilities and integral binary labels;
use fixed positive-class equal-width bins, including exact boundaries and
explicit empty/sparse bin counts. This is distinct from multiclass
top-label confidence ECE. The generic ECE supports 1–100 integer bins;
the reliability report fixes ten and limits 50,000 observations.

Each bounded report now exposes Brier, classwise ECE (null below 30
observations), positive-class frequencies by bin, sample coverage of bins
with at least ten observations, single-class/sparse status, mean normalized
binary entropy via the existing entropy primitive, and error rate for
predeclared confidence >=0.8 (probability <=0.2 or >=0.8). The latter is null
if the sample or confident subset is too small. These are descriptive
measurements, not confidence intervals or evidence of calibrated forecasts.
Low entropy is not correctness: with identical 99% confidence magnitude
and 40 resolved labels, one controlled sample is always right and the
other always wrong; ECE changes from 0.01 to 0.99 while entropy remains
approximately 0.0808. No entropy-based promotion or position sizing.

The canonical nested Stage 1 implementation attaches this review and the
matched training-prior review **after** scoring each selected outer fold,
never to the inner hyperparameter choice. Unselected/unconverged folds
retain null reports. The source fingerprint includes both newly relevant
validation and entropy modules; no old receipts regenerated. The existing
causal test flips outer labels: predictions, current frozen selection and
feature-only drift remain unchanged, but high-confidence error increases
from 0% to 100%. Actual logistic-model fixture verifies the Brier and
coverage match the same outer prediction rows. No pooling across differently
trained folds, fitting a calibrator on checked outcomes, accessing the
sealed holdout or asserting forward profitability. Fitting a separate
causal probability calibrator and independent comparison remains a later
qualification step.

Six baseline red regressions reproduced, including unselected fold
availability. Strict type/boundary coverage, sparse/single-class status
and unchanged selection verified. No execution changes.

Local v0.3.25 verification: 1,048 passed, four optional skipped; compile,
dependency consistency and wheel passed. Wheel SHA-256
`8dd0ad9862fc1c5f77eafd2e313fb67df20471378bf201aaf46f4049a2a6cb6c`.
Exact hosted checks pending.

## D4.10 — EMA20 M5 causal quote reference and sampled development replay

See [preregistered plan](research/2026-12-30-ema20-channel-m5-plan.md)
and [source clock, implementation and development results](research/2026-12-30-ema20-channel-m5-development-samples.md).
The base strategy has first real-source (hypothetical execution)
development evidence: 3,639,864 EURUSD historical bid/ask ticks,
separate Jan/Jul 2024 scopes, 45/17 resolved episodes and one unknown
gap (July then halted). Positive gross Jan PF 1.3715 collapsed to
0.0593 under the predeclared extra 6bp scenario; July resolved subset
PF fell from 0.6781 to 0. No qualification. Final 30.1% lockbox untouched.
New signal and virtual order lifecycle are test-only; standalone
MQL5 parity, full variants, real contract cost and two-year coverage
remain pending. No strategy promotion or order authority.

## D4.11 — fixed EMA20 variant and spread matrix

Previous D4.10 required hosted checks all passed. Replayed all five
predeclared variants at observed and doubled spread on both reviewed
EURUSD development months (20 independent scenario states, reused
3,639,864 unique source rows). Original base results reproduced exactly.
All 16 traded cells lost at both hypothetical extra costs; the four
H1-filtered cells generated zero signals. Session variant adds no
independent outcomes in this sample. No qualification, no holdout,
no broker orders. See [complete matrix](research/2026-12-30-ema20-channel-m5-variant-matrix.md).

Local v0.3.27: 1,064 passed, four optional skipped; 16 targeted
checks including original strategy tests passed. Compile, dependency
consistency and wheel build passed. Wheel SHA-256
`b214f80e0df54cfad88b57da9ecc1ab3caf6de13009a5134a0720c62677a4636`.
Exact hosted CI pending.

## D4.12 — gold source and frozen EMA20 variant matrix

Previous D4.11 three required CI passed. Verified 8,744,959 new
XAUUSD bid/ask rows (separate Jan/Jul 2024), zero malformed/crossed/equal
timestamp/duplicate/out-of-order; empirical UTC comparison confirmed
New York clock for these two files. Source price grid .001 USD not
broker contract specification. Fixed 20-cell gold matrix: all 15
traded cells lost after hypothetical 6/12bp additional friction;
five zero-trade cells. Combined with EURUSD 31 of 31 traded scenarios
negative, nine zero-trade cells across 40 repeated
scenario evaluations. No promotion, no holdout access.
See [gold review and results](research/2026-12-30-ema20-xau-development-matrix.md).
Local v0.3.28: 1,065 passed, four optional skipped; compile,
dependency and wheel passed. Hosted checks pending.

## D4.13 — independent review, runtime selection parity

Owner-forwarded review rechecked against exact v0.3.28 (all three required
hosted checks passed). Reproduced 442/961 same-direction multi-candidate
BTC candles where ID order picked lower evidence; fixed runtime ranking
to match historical replay while preserving protected scanner.
New trace/policy receipt distinguishes the repair. Confirmed missing
verified simulation day rollover and volume/FVG scoring portability
issues; queued independently tested changes without resetting risk
history or tuning prior evaluation samples.
See [independent review](research/2026-12-30-independent-review-followup.md).

## D5.1 — daily risk baseline boundary verified in flat simulator

D4.13 required hosted CI green. Reproduced omitted UTC day-baseline
guard and missing rollover (18 initial red regressions). Added one
reconciled exact next-midnight flat simulation transition, persisted
in existing fixture risk ledger with idempotent replay. Risk 11 after
same-day loss 11 rejected at 0.2% cap; after verified boundary equity
9,989, lifetime peak 10,000 and prior loss ceiling preserved. No
time-only reset, no inferred open-position valuation, no broker
authority. Missing or unresolved boundary blocks new risk; exits remain
available. Actual broker day baseline and carried exposures remain
unverified. See [day rollover contract](research/2026-12-30-fixture-day-rollover.md).

## D4.14 — separate volume-independent structure observation

D5.1 exact required hosted checks green. Versioned M15 FVG/BOS geometry
observer reuses the scanner's price predicates but returns non-executable
observations, preserving volume provenance and separating price-only score
from the protected candidate threshold. Strict gaps reset warmup;
availability includes delayed dependency receipts. The protected scanner
blob is unchanged. 3,639,864 already-reviewed EURUSD Jan/Jul 2024 quotes,
3,827 retained M15 bars, 184 baseline vs 675 geometry observations;
identical geometry under volume relabeling. All eight per-month/pattern/
policy diagnostic event-study cells negative at +6 and +12bp after
observed source spread. No strategy promotion or holdout access.
[Protocol, results and receipt](research/2026-12-30-portable-structure-results.md).
1,100 local tests passed, four optional skipped. Compile, dependency and
wheel passed; exact hosted CI pending. Next separately preregister/test
causal middle-candle displacement; no combined change or risk override.

## D3.8 — automatic broker and terminal inventory

D4.14 exact required hosted checks passed. User-requested read-only
Windows MT4/MT5 discovery separates installed paths and running PIDs,
preserves ambiguity and detects known executable metadata without login
or launch. Fresh paired broker/server observation and native service
server hints remain separately scoped. Existing adapter, CLI, backend
and APEX plus local broker UI use the same discovery path. No orders,
connection, credential lookup, process restart or deployment from scan.
[Contract and usage](research/2026-12-30-terminal-inventory.md).
Actual Windows PC evidence and hosted CI remain separate gates.
v0.3.32 local: 1,111 passed, five skipped (one Windows-only). Compile,
dependency consistency, wheel and locked production frontend build
passed; npm audit zero vulnerabilities. HTTP backend and proxy passed
on Linux. Browser executable unavailable locally, hosted Windows
process/real-browser tests pending.

## D4.15 — causal middle FVG displacement challenger

D3.8 exact required CI all passed including Windows and APEX browser.
Separate versioned middle vs third directional body/ATR14 assessments
reuse volume-neutral FVG geometry and canonical true ranges; no
change to protected scanner, risk or trade eligibility. Evaluated
12,384,823 previously reviewed EUR/USD and gold quotes, 1,036 geometry,
154 third-aligned and 497 middle-aligned observations. All 12
fixed-horizon event-study cells negative under both added friction
scenarios; no holdout or promotion. [Protocol and results](research/2026-12-30-fvg-displacement-results.md).
1,121 local regressions passed, five skipped; compile, dependency
and offline wheel passed. Exact hosted CI pending. Continue the
system-wide 54-topic architecture evidence map and existing APEX
control-plane gaps after hosted checks; no duplicate engines.

## D4.16 — scalping–swing hybrid profile

D4.15 exact 5828eaad5345f410056535523a64996bbfd9540a all three
required hosted checks green. Owner's new hybrid profile uses the
canonical six-timeframe precision skill and same original simulated
proposal. Separate 1R scalp and 3R swing-target arms, cost-aware
breakeven +1R and one-way trailing at +2R in the hybrid. Existing
ExecutionEngine/ReservationBook control every hypothetical fill;
no change to default strategy, no sizing increase and no authority.
Deterministic matched quote-path test proves both exits and gap-side
behavior, not profitability. Time caps explicitly unverified pending
safe chronological settlement. [Frozen profile](research/2026-12-30-scalp-swing-hybrid-plan.md).
Next: timed simulation lifecycle and independently preregistered
data/replay before promotion; continue the 54-topic architecture
crosswalk and remaining D0–D6 engineering/validation gates.
v0.3.34: 1,131 full tests passed, five skipped; additional mirrored
bearish test passed (11 focused profile tests). Compile, dependencies
and wheel passed. Hosted CI pending.

## D5.2 — observed holding-time settlement

D4.16 exact required hosted checks all passed. Optional elapsed holding
cap is bound at hypothetical fill, not order creation; SL/TP takes
priority, else first observed quote at or after deadline settles at
bid/ask liquidation side. Missing quote remains unresolved; late
exit delay, holding duration and exit reason persist through existing
decision/outcome scorecard. Scalp–swing v2 binds 30-minute/48-hour
caps. Existing risk gate, no new-day entry, stop ratchet, cost
accounting and uncapped behavior preserved. [Contract and fixtures](research/2026-12-30-simulation-holding-time-exits.md).
No historical/forward efficacy, actual broker fills or restart-safe
open timer claim. Next: repository-backed 54-topic AI architecture
audit and one integration gap, plus preregistered hybrid data/quote
replay, actual coverage and cost/carry stress as data permits.
v0.3.35 local: 114 targeted, 1,150 full tests passed, five skipped.
Compile, dependency check, offline wheel, locked frontend production
build and npm audit green. Actual loopback API/Next Portfolio timing
projection passed, including strict malformed-field rejection. Exact
required hosted CI pending.

## D3.9 — persistent GMT+2 display timezone

D5.2 exact fa5f539631e4fd754a49f197dada3e76d7490b13 all three required
hosted checks passed. Default Africa/Gaborone fixed GMT/UTC+2 until
explicit saved user choice. Browser IANA device detection and host
offset are suggestions only. SQLite persists selected zone; exact
same-origin local API, APEX and legacy manager explicit save/reset.
Session clock, daily-plan snapshot and verified UTC chart labels
use preference, without changing UTC receipts, market DST clocks,
broker CAT risk day or simulator UTC day. Corrupt preference unavailable
rather than silently overwritten. [Temporal contract](TEMPORAL_INTELLIGENCE.md).
Actual PC remains uncommissioned; no OS timezone/account change.
v0.3.36 local: 39 focused, 1,165 full tests passed, five skipped.
Compile, dependencies, offline wheel and locked production frontend
build/audit passed. Actual HTTP API and saved-zone daily task passed;
three repeats of corrected sequential fixture clock test passed.
Exact required hosted CI pending.

## D2.5 — native-inspired APEX workstation shell

D3.9 exact 2687839c1e39333f630bd1a7af6a69e29f6d452d required hosted
checks passed. User-requested desktop/mobile visual direction:
shared surface tokens, grouped 19 controls with iconography, observed
backend/MT5 and risk status, adaptive orbital workspace, cockpit
maximize/restore and reduced-motion/forced-color support, no extra
dependency. Existing backend paths and pywebview desktop host preserved.
[Design and validation](APEX_NATIVE_STYLE_WORKSTATION.md).
v0.3.37: 1,165 regressions passed, five skipped; locked production
build/audit and actual SSR HTTP passed. Rendered cloud preview
unavailable; exact Windows browser checks pending. Actual local
performance and future docking remain separate gates.

## M4.1 / D4.17 — integrated PDCA Plan/Do and institutional sprint register

D2.5 exact 683d2398a8ad7d01c3afc263d070c177ae7c0c57 required hosted
research, APEX Windows and installer checks passed; optional media
remains quarantined. The frozen PDCA plan is persisted in existing SQLite
telemetry and its digest is the UnifiedRuntime cohort ID. Exact strategy,
risk/cost profile, model/source versions, training cutoff, decision
window and account/market/session/regime scope must match before a new
simulated reservation. Decision, coverage and settlement receipts use
the existing ledger and risk book; corrupt plans block readback.
No authority, promotion, actual broker performance or Check/Act
qualification. [Plan/Do contract](institutional-programme/PDCA_PLAN_DO.md).
The [institutional baseline](institutional-programme/DELIVERY_PLAN_2026-12-30.md)
retains 23 layer-level criteria, 24 unresolved/failed-task recovery entries
and 131-module static v0.3.37 inventory, with existing gates preserved.
Next: validated Check, bounded Act proposal/recovery and exact cohort
baseline comparison; independent P0 data and risk work when feasible.
v0.3.38 local: 28 focused tests, 1,176 full regression tests passed,
five explicitly skipped; compile, dependency check and wheel passed.
Wheel SHA-256 d152ed93cd5021a2da2b5b122c90838a4ab6a2b258f41e2639b2c70d089a57aa.
All tests are synthetic/engineering evidence, not profitability.
Exact required hosted CI pending.

## D5.3 / M7 — paper entries and integration checks (v0.3.39)

The baseline at `a7704cf` passed the three required hosted workflows.
Optional Windows media remained quarantined. Six concurrent retries with
different timestamps recorded six decisions for one setup. Expired and
cancelled orders also remained unresolved across restarts. The same
reproduction now records one decision. The paper ledger distinguishes
unfilled orders, missing evidence, fills and settled trades in Portfolio.
See [entry reconciliation](TELEMETRY_INTEGRATION.md#paper-entry-reconciliation-v0339)
and recovery entries F25–F26.

Run the following from the repository root in the project test environment.

```bash
python scripts/audit_integration_gaps.py
python -m pytest -q -rs
```

The first command checks Python file references in the layer acceptance matrix
and runs selected integration tests for each layer. JSON goes to standard output
and test diagnostics go to standard error. Missing suites, untested new layers,
skips, empty results and failures cause a nonzero exit. The first review item
prioritizes higher severity and direct failures. A missing reference calls for
inspection before changing the implementation. The script cannot modify source,
promote a strategy or submit orders.

The runtime tests discover the `require_*` switches, compare their policy
fields, and verify that missing evidence reaches the ledger and the decision
explanation without reserving risk. The first run reproduced seven failures
in the explanation path. All 12 switches now pass these fixtures. The hourly
development task checks for concurrent work and verifies one change at a time.
When the focused checks pass, inspect remaining acceptance gaps and actual
data dependencies. Passing a fixture leaves outstanding broker, recovery and
economic validation requirements in place.

Local evidence on 30 December 2026 included 446 focused checks covering
23 layers and 1,219 full-suite passes including the optional CPU sequence
tests. Windows process discovery was skipped on Linux. The production
frontend build, Python compilation, dependency consistency and offline
wheel build passed. Chromium exercised the installed wheel and Portfolio
through both HTTP servers with synthetic quotes and a fixture terminal.
Corrupt entry counts cleared stale results. No real trading or deployment
was performed. Hosted checks for this candidate are tracked in PR #35.

## M4.2 / D4.18 — evidence-bound PDCA Check (v0.3.40)

M4.1 exact a7704cf required hosted workflows all passed. D5.3 reached
the same branch independently during this increment; exact f7071e2
research-engine CI 52838898327, APEX 52838899304 and Windows installer
52838898210 passed. Optional media remained quarantined. Rebased the
Check work onto that tested tree and reused its paper_entries lifecycle
rather than duplicating it. Terminal expiry/cancellation is a nonfill,
unknown and unsettled fill remain unresolved, and late evidence cannot
qualify a frozen settlement window.

Check now reads the exact registered candidate and baseline cohorts from
one bounded existing telemetry snapshot; validates cycle/decision/entry/
outcome links, indexes, model/time/risk-cost scope and matched attempt
bars; persists content-addressed Check receipts separately from trades.
A same-time matched closed-return-on-entry-equity bps difference is
descriptive only. Missing/no-trade/late/mismatched/insufficient outcomes
stay explicitly distinct, without invented return or approval.
[PDCA Check contract](institutional-programme/PDCA_CHECK.md).
The [deduplicated institutional knowledge crosswalk](institutional-programme/QUANT_KNOWLEDGE_CROSSWALK_2026-12-30.md)
links SSRN, BIS, CME, GFXC, AQR, ALFRED, LEAN and forecast research to the
same seven workstreams, with no duplicate engine.

Exact red regression on f7071e2: missing check_pdca_plan; green 66
focused Plan/Do/Check/entry/coverage/ledger tests. Final local 1,231
full regressions passed, five skipped; compile and pip-check clean;
wheel SHA-256 36090699e3b18d0dd7bae0529b1b053ae2207f3231e5a2c20ca10f8dd8965796.
Synthetic and local unattested evidence only. No continuous account
equity path, power, trial denominator, actual broker fill, statistical
qualification, automatic promotion or order authority. Next M4.3 Act
is a bounded, auditable recovery/challenger proposal using validated
Check and existing self_improvement contracts, not deployment.
Exact required hosted CI pending.

## D5.4 / M6 — risk decisions at observation time (v0.3.41)

On 30 December 2026 the three required workflows passed on `b0fe77c`.
In a synthetic replay, a cancellation dated 12 seconds after the start
released a risk hold at second 5. The ledger then accepted another
reservation at second 6 while the first submission was still uncertain.

The durable fixture ledger now uses only observations available at the
decision time for fills, releases and settlements. A future update cannot
clear uncertainty for new risk. Retries cannot read a later result. Replay
refuses an applied transition that predates its supporting observation.
Preserve such a journal for review and reproduce the fixture in a separate
database from the original events in time order.

All ten new cases failed on `b0fe77c`. Locally, 75 focused tests passed
from source and the installed wheel. Six concurrent retries produced one
release at second 12 in each cancellation and rejection scenario. The
23-layer audit passed 456 checks. The full suite passed 1,245 tests and
skipped Windows process discovery on Linux. Compilation and dependency
checks passed. See PR #35 for hosted results. These tests cover simulated
accounts only. Actual broker reconciliation in F15 remains open.

## M1 / M5 — MCP discovery credential boundary (v0.3.42)

The fitness review reproduced an unbound configuration: a syntactically
valid arbitrary HTTPS destination or stdio command could be combined with
an environment-backed token and a boolean approval. No actual credentials
were accessed or transmitted. The existing gateway now requires explicit
approval **and** a separately trusted, exact immutable server configuration
(name, transport, endpoint or absolute executable and arguments, secret
reference and authentication header). Callers must obtain that approval
from operator-owned configuration, never copy it from untrusted output.
There are no existing runtime gateway callers to migrate.

The guarded HTTP client disables environmental proxies, enforces the exact
approved URL on every request, and rejects redirects before the MCP SDK
can follow them, including same-origin redirects. The provider-specific
Financial Datasets API-key endpoint remains supported. The stdio adapter
uses explicit arguments and a secret-shaped environment reference; a known
and independently authorized executable is still required. This is not a
sandbox for untrusted subprocesses. SDK 1.30.0 and 2.4.1 are exercised
using their real initialization/list-tools pagination and synthetic
in-memory HTTP transports; no external provider or process was contacted.
An unsupported SDK fails closed.

On the parent, 16 targeted cases failed with the missing exact approval and
input checks; 37 targeted cases passed on both tested SDK versions,
including cross-host, same-host-path, scheme redirects, changed destination,
unapproved token references, unknown SDK, and the preserved API-key provider.
See the [fitness baseline](institutional-programme/CODE_FITNESS_BASELINE_2026-12-30.md)
and F28–F36 recovery register. No order or deployment authority.

Final local regression: 1,278 passed, five skipped (optional CPU models and
Windows-only test), 18 warnings; compile and dependency consistency passed.
The installed v0.3.42 wheel also passed all 37 focused SDK 2.4.1 cases.
Gateway coverage on that wheel: 97/107 statements (90.65%) and 39/50
branches (78.0%), versus zero measured execution in the fitness baseline.
Wheel SHA-256: f504e66bf0ee22d82988ee687fcadb6236c42b988fefb5d47a74efa8ce921a09.
Exact hosted checks pending; no production-provider credential verification.

## M1 / M5 — provider credential prompts and local keychain (v0.3.43)

User requested API-key prompts where not already implemented. Existing
Credentials panel did not configure a provider key vault, although
SecretBroker supported environment references and the MT5 CLI prompted
for its terminal key. Reused SecretBroker and the existing native keychain
provider to add a single managed Financial Datasets market-data credential
at its exact approved endpoint. APEX Credentials / Market data leads
to the masked local prompt, safe status, save/replace/forget, and explicitly
approved read-only discovery. Additional providers must have reviewed,
bound adapters; they are not advertised as currently connected. No API
key is exposed in responses, tool metadata or SQLite. Test saving alone
does not initiate discovery; existing MT5 prompt remains. No trading,
deployment, or remote tool invocation authority.

The nine initial targeted cases failed against the original SecretBroker.
Final focused groups: 73 passed, including native-backend refusal,
environment precedence, unknown provider, exact origin and busy rejection,
real SDK synthetic transport, masked CLI prompt and no-network denial.
The production frontend build/type check and seven real loopback
Next.js→Python proxy checks passed. The local Chromium executable was
absent and browser download was denied; added a dedicated Windows CI
browser fixture with synthetic key and mocked discovery. Local rendered
browser proof remains pending hosted CI. See
[provider API keys](institutional-programme/PROVIDER_API_KEYS.md).

Final full regression: 1,293 passed, five skipped, 18 warnings.
Compile and dependency checks passed. Wheel SHA-256:
42506b3628d796e030642b45f07d1a61b3ce5a9bbf0ca59f46d3962cd9f1764e.
The exact v0.3.42 parent `615a2c6` passed all three required hosted checks;
optional media remains quarantined. The v0.3.43 exact hosted checks are
pending. No actual credential or provider authentication was exercised.

## M2 / M3 / M5 — Apify economic-calendar overlay (v0.3.44)

User approved connecting Apify in ChatGPT and the trading system. ChatGPT
connector requires the user's custom connector OAuth; instructions
provided after checking the official docs and directory. No Actor run was
started or actual credentials supplied. The Actor documentation describes
usage-based pricing, US/UK only, no consensus estimate, and UK reference
dates/rate-change detection rather than reliable scheduled release coverage.

Reused the local provider keychain and macro gate. Explicit import of a
completed, successful, exact Actor run via fixed Apify HTTPS GET requests
checks identity, dataset completeness, response and row bounds, strict
UTC/source/value metadata, deduplication and conflicting duplicates.
Known provider/token/scope only; redirects and arbitrary URLs rejected.
The separate content-hashed local receipt cannot replace newer run
evidence with older. The existing daily plan and guarded UnifiedRuntime
compare exact-known indicator/country timing, note discrepancies and
add conservative near-release vetoes without ever clearing a failed
primary gate. UK/reference and change-date rows do not cause time
blackouts. Revised values separated from claimed first prints and
future values stripped; supplemental actual/forecast/surprise all null
in decision payloads. No calendar certification or trading authority.

Prior commit had no Apify calendar adapter (focused import failed).
22 new focused module tests passed, including actual guarded runtime
abstention before forecast/reservation, HTTP redirect rejection and
read-only completed run identity/cap checks. Full local regression
1,315 passed, five skipped, 18 warnings. Compile/pip-check, production
Next.js build/type check and seven real production Next/Python checks
including daily-plan task and supplemental veto passed with mock data;
no real provider call. Wheel SHA-256:
742150bb2078804b7052e69c49abd56d6522e47e07b647a3828eb1ae8018a09a.
Exact v0.3.43 parent `391f344` has all three required CI checks green
(including credential browser), optional media remains quarantined.
v0.3.44 hosted checks pending; actual OAuth/key, dataset and source
commissioning separate. [Integration guide](institutional-programme/APIFY_CALENDAR_INTEGRATION.md).

## M4.3 — PDCA Act evidence-bound recovery (v0.3.45)

Existing SelfReengineeringPipeline now consumes PDCA Check IDs through
the existing telemetry ledger, re-evaluating candidate and baseline
receipts at current UTC within one SQLite transaction. Stale or
re-sealed inconsistent Checks cannot create a recovery action. A typed,
immutable action links Plan and Check, distinguishes missing/unresolved,
no-trade, insufficient sample, unsuccessful and positive descriptive
outcomes, and explicitly requires new development/independent validation.
Identical evidence at different Check timestamps, concurrent requests
and restarts create one action, not repeated recovery tasks. Historical
actions remain historical. No automatic parameter selection, retraining,
approval, promotion, holdout reuse, risk changes or order authority.

Ten initial failing tests on v0.3.44, thirteen new Act cases and 55
focused Plan/Do/Check/Act/self-improvement regressions passed. Full
local 1,328 passed, five skipped, 18 warnings; compile/pip check passed.
Wheel SHA-256 fcf8f85616371fb2e1fa8cf4abcae2f037b024413be8e8cd664597e38b83f73e.
Exact v0.3.44 Apify parent 4f57dc6 passed research, APEX Windows
(including credential/calendar browser tests) and installer CI; the
optional media audit remains quarantined. v0.3.45 exact hosted checks
pending. F30 backup schema qualification must now include pdca_actions.
See [PDCA Act](institutional-programme/PDCA_ACT.md). No economic or
broker qualification is claimed.

## F29 / M6 — strict advisory trade-plan validation (v0.3.46)

The existing public helper formerly accepted NaN/infinite inputs,
wrong-side structural invalidation masked by ATR buffer, invalid trailing
multipliers and unrepresentable trade plans. It ignored break_even_at_r.
The corrected helper validates every input and derived quantity, preserves
the existing cost-inclusive R and gross target-distance convention, and
separates the favorable activation threshold from the estimated stop
price. Long/short, zero cost/buffer, independent trailing, invalid numeric
types, negative settings and overflow/underflow geometry are tested.
The existing break_even_trigger field now returns the activation price;
callers needing the cost-aware stop should use break_even_stop instead.
No production in-repo call sites were found and the independent risk
governor/routing/position-sizing authority are unchanged.

78 failures and 22 passes reproduced on exact v0.3.45 parent with 100
new cases; all 100 now pass. 123 focused tests and full local 1,428
passed/5 skipped/18 warnings; compile/pip check passed. Wheel SHA-256
b2b5ce88ae7f13a4cecfabb82454fdd967d054783360ee7800d818fcf8eb0b6c.
Exact v0.3.45 PDCA Act parent 826790e passed research, APEX Windows and
installer hosted CI; optional media remains quarantined. v0.3.46 hosted
checks pending. See [Advisory trade plan](institutional-programme/ADVISORY_TRADE_PLAN_VALIDATION.md).
No actual broker fill or profitability evidence.

## F30 / M1 / M9 — versioned full state recovery (v0.3.47)

The old backup manifest only required eleven legacy telemetry table
names; it accepted snapshots missing newer paper and PDCA state.
The current v2 contract binds all 20 telemetry/demo tables and all
named schema objects, with fingerprints derived from the actual
TelemetryStore, DemoLedger and TaskManager constructors. The manifest
counts paper decisions/entries/outcomes/cycles, PDCA plans/checks/actions,
timezone and MT5 episode reviews, and the existing broker/diagnostic
tables. Missing tables, altered columns/key/index definitions,
unexpected triggers/tables and schema-contract mismatches fail closed.

Version 1 is explicitly legacy-integrity-only; staged recovery cannot
be qualified as current. Explicit migrate-legacy reissues v2 metadata
in a new directory only if the existing bytes already satisfy the
complete contract, preserving original time and digests. Incomplete
legacy data remains staged-only for reviewed migration; no fabricated
empty history or automatic activation. The original backup is unchanged.
The existing test drill reopens staged paper and PDCA evidence, comparing
exact receipts, performance and coverage with original records.

18 red on v0.3.46, all 18 new cases now pass. 125 focused recovery,
ledger, installer and PDCA tests pass; full 1,446 passed, 5 skipped,
18 warnings. Compile/pip check and wheel SHA-256
dfd07248f4d2ae81507d514f3e010d4b1318cda4c8590b50436078bf50e52f96.
Exact v0.3.46 parent f591815 passed research/APEX Windows/installer CI;
optional media remains quarantined. v0.3.47 hosted checks pending.
See [local recovery guide](LOCAL_STATE_RECOVERY.md). Actual PC recovery,
data/model stores, ACLs, encryption, RPO/RTO and activation remain
separate. No actual broker orders, risk authority or deployment changes.

## F31 / M5 — noninteractive frontend fitness gate (v0.3.48)

On the exact v0.3.47 parent, npm lint opened the deprecated Next lint
setup prompt and exited nonzero. The earlier fitness audit found one
JSX escaping error and eleven warnings (six hook-dependency / five
unused values); current checks reproduced those findings. The existing
Next.js 15 Core Web Vitals and TypeScript ESLint presets now run through
a committed flat configuration, explicit existing lockfile dependency
and zero-warning command. CI checks lint and three Node contract tests
before production build. No rules globally suppressed.

The JSX text escape preserves its displayed wording. Three generation
cleanup warnings were intentional numeric-reference invalidation, not
DOM references: a shared helper retains the latest-generation semantics.
The timezone request callback is stable and reads the current onSaved
callback without restarting initialization on parent polling. The
reasoning web includes its palette dependency and uses semantic event
identity, filtering helpers against the current roster instead of
replaying identical poll objects. Five unused private values were
removed after reviewing references; comparison identity still excludes
only the testing mode. Pure contract tests exercise these invariants.
The hosted browser suite adds an out-of-order native chart response
after a bundled selection and timezone initialization during parent
status refresh; existing 19-panel/read-only browser tests preserved.

Local final results: npm lint zero errors/warnings, three frontend
contract tests passed, production Next build and TypeScript passed,
seven actual production Next/Python loopback checks passed using
isolated native receipt fixtures, npm audit zero known vulnerabilities.
Local browser binary is not available in the attached Linux environment;
the new actual rendered browser checks are pending hosted Windows CI,
not reported as passed. Python full suite 1,446 passed, five skipped,
18 warnings; compile/pip check and wheel SHA-256
d1c64ea60a0c4bea979f860c2d98c62396bfc268bffac9d56503f87ca1c4e618.
Exact v0.3.47 parent ef6a514 passed all three required hosted checks,
optional media remains quarantined. v0.3.48 exact hosted CI pending.
No actual local PC commissioning, broker order or deployment authority.

## D5.5 / M6 — account-wide fixture deal identity (v0.3.49)

On the exact 5467a60 parent, two synthetic intents could claim the same
entry or exit ticket. Each reservation then settled independently, turning a
single gain into two credits. The lifecycle ledger now normalizes positive
ASCII ticket identities and checks them across every deal event for the
account while holding the existing SQLite writer transaction. Leading-zero
aliases are treated as the same ticket. A previously duplicated journal is
rejected during durable-risk replay and is left unchanged. Separate fixture
accounts retain isolation.

Eleven red regressions reproduced the defect on the parent. The fix passes
60 focused ledger/risk tests, 108 focused risk and broker tests, 467
integration probes across 23 layers, and the full Python suite at 1,461
passed with one Windows-only skip. Compilation, dependency consistency and
diff checks pass. This is simulated evidence only. Actual broker deal
reconciliation remains open under F15/F16.

## F40 / M3 / M5 — market key-level detection and analytics (v0.3.50)

User requested market key-level detection and analytics. Existing
confirmed swings, latest closed candle extremes, rolling high/low,
mapped equilibrium, active validated FVG/OB boundaries and first-two-M15
session opening ranges now feed one cross-timeframe key-level review.
Only qualified D1/H4/H1/M30/M15 frames contribute. Grouping uses a
complete-link width bound of 0.1 known M15 ATR; exact source duplicates
are collapsed, provenance and role retained, and distinct timeframe/
origin counts are not claimed independent evidence. Rank is descriptive
breadth, touches and distance; nearest above/below, ATR/bps proximity,
touch counts and closed-candle rejection/sweep/break/ambiguity labels
are available. Reactions use only the bounded contiguous M15 window
after all contributor availability, with review-time bandwidth explicitly
retrospective. Existing central top-down/shadow runtime and APEX trading
strategy task reuse this review; no change to signal qualification,
position sizing, risk governor or broker authority.

Six red feature regressions on exact v0.3.49, eight new focused cases
pass; 25 focused structure/top-down/precision tests, full 1,465 passed,
five skipped, 18 warnings. Compile/pip check, ESLint zero warnings,
three frontend contract checks, Next production build and TypeScript
passed. Actual production Next/Python completed a bundled top-down task:
49 groups, 32 reported, all five timeframes, nearest levels and execution
lock verified. Historical fixture only, not current market data or
profitable edge. Browser test extended, actual Windows rendered result
pending hosted CI; local Chromium unavailable. Wheel SHA-256
e9946151a605ee5ffd01ecdac05ab023cc4404782577562547e42cb00be2a852.
Exact D5.5 v0.3.49 parent f02cec8 passed all three required hosted
workflows; optional media remains quarantined. See [key level analytics](institutional-programme/MARKET_KEY_LEVELS.md).

## R1 / F41 / M5 — causal spread-tail cost reserve (v0.3.51)

The institutional quant knowledge supplement prioritizes cost forecasting
without duplicating signal engines. Scope-preserving bid/ask aggregation
uses actual duration, a bounded 60-second maximum quote hold and complete
15-minute coverage; missing windows are not imputed. Receipt-time and
archive event-time assumptions are separate. A historical session Q90
and all-session Q90 forecast are calculated only from known, completed,
non-overlapping horizon targets. The existing FX cost review optionally
reserves the greater of both upper estimates and the observed spread,
retaining explicit fees, swap, slippage reserve and the 2.5x hurdle.
The runtime gate, paper provenance, decision explanations and coverage
receipt carry the spread policy. Prospective and hybrid review reject
archive event-time assumptions. No trading authority changes.

Prior-viewed EURUSD Jan/Jul 2024 archive, 530 matched 15-minute and 90
matched 60-minute predictions; 366/124 missing targets and 64/26 missing
forecasts, respectively. Session versus all-session versus last-spread
pinball losses: 0.01379/0.01010/0.07188 bps (15m), and
0.00885/0.00865/0.08687 bps (60m). Session challenger does not beat
simple all-session Q90; both exceed nominal 90% coverage in this
descriptive sample. No independent qualification, trading P&L,
promotion, or final-lockbox access. Two runs yield identical JSON
SHA-256 8a6db11c759eaf1c6f22f3649bc38beadf3942997cdba3884b628c5cc8729e5f.
New alternate Dukascopy request returned HTTP 503; no missing data
invented. See [spread forecast](institutional-programme/SPREAD_FORECAST.md)
and [evidence](research/2026-12-31-spread-forecast-development.json).

Initial red tests on exact parent; 17 focused new cases, 85 focused
spread/FX/runtime tests and 32 spread/integration-gap tests pass.
Full suite exposed missing gate enumeration and decision explanation;
both repaired before final full run: 1,483 passed, five skipped,
18 warnings. Compilation, pip check, wheel build and diff checks pass.
Wheel SHA-256 81d7fbe738956a03a1a0a6d804f5717ab01f2d8bd6a25d4d72e2b7262b4a7e37.
Exact parent v0.3.50 788dfe6 passed required research-engine, APEX
Windows and installer workflows (52889979844, 52889979811, 52889979926).
Optional media remains quarantined; candidate hosted CI pending.

## F42 / M1 / M6 — durable fixture-risk journal recovery (v0.3.52)

The durable fixture risk book uses the canonical telemetry SQLite database
and creates `fixture_risk_events`. The versioned state-recovery contract did
not recognize that table or its schema fingerprint, so a valid backup failed
closed with `state schema contract mismatch` whenever the fixture journal was
initialized. The v2 contract now accepts the existing canonical schema with
or without this fixture-only table, reports and restores it when present, and
continues rejecting any other unexpected schema change. A synthetic backup
and staged-restore drill verifies the journal table survives unchanged. This
is local fixture evidence only. Actual broker reconciliation, recovery on the
user's PC and execution authority remain unverified.

## R4 / F43 / M2 / M5 — point-in-time CFTC futures positioning (v0.3.53)

One bounded public CFTC adapter uses the reviewed financial futures-only
and disaggregated futures-only datasets with eleven exact contract
mappings, category separation, positive open interest and consistent
counts, duplicate/conflicting-record handling and FX pair orientation.
Reviewed ordinary release schedules use Eastern daylight saving time;
holiday exceptions and actual publication timestamps remain unknown
where unsupported. No report-date backfill: every row becomes available
only at the observed retrieval receipt; five-figure history does not
become thousands of independent vintage observations. Historical
percentiles are explicitly retrospective as-retrieved. Ten-day stale
check and unsupported symbol rejection. Raw receipt hashes and a
canonical catalogue entry persist; named local snapshots feed the
daily plan, and optional runtime context is included in paper attribution
without altering decisions or risk authority.

Eleven actual public reads, 53 rows each (583 scoped reports), latest
report date 2026-12-28. The complete receipts were observed between
04:02:36 and 04:02:59 UTC on 2026-12-31; the final validator returned
unavailable one microsecond before each observed receipt. Canonical
Parquet integration verified on 53 EURUSD rows. No API credentials,
paid calls, broker orders, or trading P&L. See
[CFTC guide](institutional-programme/CFTC_POSITIONING.md) and
[actual retrieval summary](research/2026-12-31-cftc-positioning-development.json),
SHA-256 788b1d9b6b1571fb0f848cdd9d4043b741e6a9bca2dd200fc8d962e817386594.
Raw receipts retained separately in development archive; no independent
publication attestation, forward performance or strategy promotion.

Red feature test on exact v0.3.52 parent, 22 new cases, 126 focused
integration tests, 1,506 full regressions passed, five skipped and
18 warnings. Compile, dependency check, wheel build and diff clean.
Wheel SHA-256 58e3d508d243d3e3c3e254ab35a15170c3ff5f0497652c630b1d10035d94195d.
Exact v0.3.52 e9858f1 parent passed research, APEX integration, installer
workflows (52893477065, 52893477062, 52893477077). Optional media
52893477096 remains quarantined. Candidate hosted CI pending.

## R2 / F44 / M4 / M5 — matched ORB placebo controls (v0.3.54)

Before evaluating data we froze [the study plan](research/2026-12-31-orb-matched-control-plan.md)
(SHA-256 222637818bbdb1783ed7a8242a1162ae1be93a5c72ad9e5cf2c51a78d5c6ec2e).
Existing M15 ORB scanner and existing quote-protection replay are reused;
08:00 London compared with 07:00/09:00 time-shift and fixed-seed
volatility-only controls, common quote-covered sessions, no signal = zero
opportunity return, actual bid/ask base plus 2 bps costs, doubled observed
spread plus 4 bps stress. One-second post-close requested entry, first
recorded quote, causal ATR, identical fixed-protection/time exits. Paired
calendar-week block bootstrap, 5,000 runs, Bonferroni family alpha .05/16,
approximate MDE and explicit sample/coverage thresholds. No hidden missing
sessions, per-arm selection or promotion.

Prior-viewed January/July 2024 EURUSD/XAUUSD archives, 92 planned weekdays,
75 matched asset-sessions (EURUSD 30/46, gold 45/46). 26/31 08:00 ORB
trades, base net -0.209/-1.736 bps per session and stress
-2.074/-4.560 bps. EURUSD 08:00 less negative than all controls; gold
09:00 control slightly less negative than 08:00. No profitable arm;
both studies inconclusive with nine/ten weeks, below predeclared
100 sessions/20 weeks, no independent edge or promotion. Results
[summary](research/2026-12-31-orb-matched-control-results.json) SHA
6a425112837263b58b407c194d63409831999b3cec4b2a7603e6ad5c2325e656,
full report SHA b1044656a29d7783e699d79df7c4802fbafc2cf0b5f6319caa455ae5e57b8ac6,
and deterministic summary recomputation match. No holdout accessed.

Red feature test on exact v0.3.53 parent; eight new cases, 43 focused,
1,514 full regressions passed, five skipped, 18 warnings. Compile, pip
check, wheel and diff pass. Wheel SHA-256
44fa73fa258bf8e5aa62d74434df6c04d239d0d64ed298d561e899ba48180256.
Exact parent CFTC v0.3.53 8f2c2ba required CI all green
(52898544776 research, 52898544733 APEX, 52898544822 installer);
optional media 52898544766 remains quarantined. Candidate hosted pending.

## v0.3.55 — Options sensitivity and order-flow reversal context

F45: [exposure/flow context](institutional-programme/EXPOSURE_AND_FLOW_CONTEXT.md).
Gross OI delta/gamma exposure separated from explicit supplied signed
inventory; no inferred dealer exposure. Existing true-footprint and
absorption predicate joined with closed-window exhaustion diagnostic.
Caller-attested input, fixture-only validation, no new signal or
execution path. Real provider-chain ingestion, depth and independent
cost-adjusted predictive validation remain future work.

Red: seven new footprint cases failed on parent (missing context);
options module absent. Green: 105 focused cases, 1,543 full regressions,
five skipped, 18 warnings; compile, dependency check, wheel and
diff check passed. Wheel SHA-256
46f041994abea9993fa8516110ab872ec7e3570fece73e1ebf3be331f279cf8e.
Parent exact v0.3.54 required hosted checks passed
(52906391011 APEX, 52906391008 installer, 52906391036 research),
optional media audit 52906391013 continues quarantined.

## v0.3.56 — R3 / F46 complete declared trial-family accounting

[Trial family](institutional-programme/TRIAL_FAMILY_ACCOUNTING.md)
now retains failed and missing named attempts, requires identical
date grids and reuses raw-count DSR/PBO and correlation breadth.
Shared-week max-bootstrap gives descriptive simultaneous paired
bounds against the fixed no-trade reference. No risk/authority change.
New actual prior-viewed BTC H2 2022 audit: 144/144 registered variants
completed, versus 18 unrestricted in the old report; 17,664 M15
candles, 552 funding events, 184 days, 27 week blocks. Eight no-trade
paths remain in the raw count; duplicate paths invalidate DSR/PBO,
full effective breadth undefined, measurable 136-column breadth
9.807. No positive net mean or lower bound at frozen 20bps.
The global denominator, PDCA persistent binding and independent
out-of-sample profitability remain unverified.

New family API absent on parent (red), ten new regressions, 50
focused tests, 1,553 full passed, five skipped, 18 warnings.
Compile, dependency check, wheel and diff passed. Wheel SHA-256
55b14d1a93d036213c8f88f9024c319405355b3188870c38134c749341e81c11.
Exact v0.3.55 parent required CI green (52909959601 research,
52909959603 APEX, 52909959656 installer), media quarantine
52909959593 remains separate. Candidate hosted CI pending.

## v0.3.57 — R3 / F47 persistent trial family through PDCA

[Durable PDCA binding](institutional-programme/PDCA_TRIAL_FAMILY_BINDING.md):
registration requires all exact local development cohort plans before
any member evaluation; fixed baseline, matching scope/windows, unique
membership and local registration digest. Family Check v2 captures
every member status/evidence key in one bounded transaction; Act
recomputes the entire family, detects changed other-member evidence,
and proposes recovery when an otherwise descriptive Check has an
incomplete family. Existing unbound v1 receipts remain compatible.
Opt-in registry tables survive staged recovery using exact additive
schema fingerprints; missing/partial tables fail closed when referenced.
No DSR/PBO from closed episodes, no statistical or trading authority.

Four red cases on parent missing durable registration; ten new
regressions, 75 focused checks, 1,563 full passed, five skipped,
18 warnings. Compile, dependency check, wheel and diff passed.
Wheel SHA-256 c13d88d49f61698c89e6bc5b0c0dfde818e4a8ac0f9cdd1bc0c4af7bed4851b5.
Exact v0.3.56 parent required CI green (52913064334 research,
52913064337 APEX, 52913064333 installer); optional media
52913064336 remains quarantined. Candidate hosted CI pending.

### M2 / R4 / F48 — economic release observation vintages, v0.3.58

The parent treated a post-release-only actual/forecast difference as a
surprise. The existing macro context now distinguishes that descriptive
difference from a comparison between an actually earlier observed consensus
and the first subsequently observed released figure. Immutable bounded
receipts, exact UTC receipt and scope checks, event identity/revision
handling, no backdating, future receipt exclusion, canonical archive and
catalog linkage. Later revisions cannot rewrite the observed comparison.
Existing daily-plan/runtime and Apify timing overlay reuse the same gate;
APEX separates latest values from observed vintages and prior revisions.
No trade authority, model promotion or first-print/calendar verification.

Actual read-only Impact response 62 events at 08:00:10.215 UTC, 55 EURUSD
relevant, 9 descriptive differences, 4 previous-period revisions,
4 pre-release observed EURUSD-relevant forecasts, zero paired actuals.
Archive and catalog repeat verified; independent after-release evidence
still required. See institutional-programme/MACRO_CALENDAR_VINTAGES.md.
No sealed holdout or separate prospective evidence used.

Parent reproduced incorrect surprise; missing vintage API red.
15 added tests, 47 focused passed, final 1578 passed / 5 skipped /
18 warnings. Compile, pip check, wheel, diff, frontend lint / contracts
(3), production build, npm lock audit (zero vulnerabilities) and actual
Next loopback daily-plan task passed. Local browser binary absent and
download unavailable; new fixture checked by hosted APEX smoke pending.
Wheel SHA-256 f3ad75e495f389e809cdea0d0e184bf173deeb204852c26bf4eb2b9c7209b51f.
Exact v0.3.57 parent required CI green (52921187067 research,
52921187064 APEX, 52921187090 installer); optional media 52921187050
remains quarantined. Candidate hosted CI pending.

### M1/M9 / F49 — repair PR media and security workflow, v0.3.59

Direct request 31 Dec: fix all failing PR runs. Exact v0.3.58 parent
8e8a63979f9c800553d116c1ff0e9c87a9416fe8 required CI passed (52928838223
research, 52928838220 APEX, 52928838203 installer); separate media run
52928838194 failed nine tests due to missing ML dependencies and its
dependency security gate due to CVE-2026-137940 in Pillow. Both root
causes addressed, not waived: provide the full relevant test profile,
replace the unneeded Pillow metadata import with bounded standard-library
image header inspection across the six supported detected container
families. Legacy media extra now requires no external codec; no pixels,
EXIF values, OCR or frame decoding, no upstream Pillow CVE fix claimed.
Full media and security gate remains, same workflow name, actual
replacement profile asserted Pillow-free, no ignored advisories.
F32 document-XML review remains independent and incomplete.

Clean installed replacement profile: 9 dependency-based red failures
reproduced on parent, 16 image metadata red cases, 22 new regressions;
43 combined focused; 1600 passed / 5 skipped / 18 warnings with strict
unraisable warnings, compile and pip check pass; pip-audit 83 external
distributions, zero known findings, one project package not on PyPI
explicitly unauditable. Wheel SHA-256
fef9446352bf20691f95dab30a19ce27e6937626740a24d9beabe614ddc2aaa0.
Candidate exact hosted runs pending. No broker, installer activation
or deployment authority. See institutional-programme/PR_MEDIA_GATE_REPAIR.md.

### F49 follow-up — portable image classification, v0.3.60

v0.3.59 exact Windows audit passed security (zero known findings) and
all original missing-dependency tests. The installer and media strict
runs each found the same single Windows-specific failure: missing WebP
MIME registry entry classified a truncated named image as text.
Root cause reproduced with a missing MIME registry; explicit, portable
image extension fallback for PNG/JPEG/GIF/BMP/TIFF/WebP/ICO, signature
precedence preserved. Ten new no-registry cases; 40 focused media and
1,610 full strict local tests passed (5 skipped, 18 warnings), audit zero
known external findings; compile, pip check, wheel and diff passed.
Wheel SHA-256 b5f6572ceb24000e7d729662619ef147faa277238feffc8b815452590ad678dd.
Parent research 52931446698 and APEX 52931446627 passed; media
52931446637 and installer 52931446634 failed only the one reproduced
Windows MIME assertion. Candidate exact all four hosted runs pending.
Same F49 milestone, not an additional completed acceptance gate.

### R5/F50 — balanced currency momentum / trend reference, v0.3.61

Fixed new diagnostic preregistered before numerical data/evaluation.
Seven H.10 USD currencies normalized to USD per foreign currency,
monthly nonoverlapping common grid, prior-reference lag, publication
interruption excluded, same trailing risk estimate and down-only active
portfolio volatility matching, neutral initial USD leg, fixed comparator
and reverse hybrid ablation. User's earlier forward windows and protected
observer/lockbox not accessed. Indicative reference only, no execution,
actual carry or first-vintage authentication. Six frozen arms and 12
paired cost contrasts; retain all abstentions and missing opportunities.

Actual 4,342 common reference dates, 169 in-scope incomplete dates,
182/183 eligible monthly episodes in the two pre-2019 segments; 16
calendar-year blocks, 5,000 shared resamples. All six arms negative
at both 12/24 bps round trip plus 1/2 bps/day adverse financing
assumptions. Hybrid rank -17.325/-34.024 bps per eligible episode;
identically exposed reverse hybrid -16.073/-32.772; difference -1.252
bps, familywise nominal lower -20.822. No directional edge or
promotion; less loss against always-active losing comparator can
reflect abstention and gross exposure. See CURRENCY_MOMENTUM_REFERENCE.md
and plan/report summary. Plan SHA 1b8083e8c7058f2c54ede83d3f3ace13bcb1a36f91ed5fa40669bb5f9285c5ba;
summary SHA 298db9e25719b70574726cb81b4b48fc35b48a8cb0826b6c5101c000e3f4e6e5.
Final output reproduced exactly under source/plan hashes without
reselecting any parameter.

Parent API absent, eight new cases (orientation, ties, matched risk,
no future influence, lag, duplicate/missing scope, complete grid and
shared bootstrap, invalid receipts/numeric values). 1,618 strict local
passed / 5 skipped / 18 warnings; compile, pip check, wheel and diff
pass. Wheel SHA-256
939cc9d7e48a72d4bdc66b9e29cb81ee8985653070540b48efcde406d14d6d6e.
No new runtime dependency. Exact v0.3.60 parent all four green:
52932641604 research, 52932641517 APEX, 52932641552 installer,
52932641547 media (both Windows audits zero known findings).
Candidate exact hosted checks pending. Independent executable cost and
future evidence still required; no deployment or broker change.

### R6/F51 — covariance shrinkage and down-only reference scale, v0.3.62

Existing covariance stress now includes an optional data-driven
Ledoit-Wolf diagnostic with consistent n-1 scale, signed fixed
portfolios, matrix rank/condition and explicit missing/constant
evidence. Existing fixed diagonal/comovement/tail stress unchanged.
Shared adaptive-exposure helper can only reduce a reference scale versus
ordinary sample variance, never augment it; no change to actual lot,
margin, risk governor or order routes. Shared year-block inference
deduplicated; R5 prior receipt reproduced exactly.

Frozen 183/183 monthly risk-only windows from exact previously-viewed
H.10 scoped reference bytes, 16 year blocks, three static baskets
(equal-long shared USD, balanced USD-neutral and AUD/NZD hedge),
sample vs fixed diagonal vs Ledoit-Wolf. Mean QLIKE difference
sample-minus-LW +.05082 balanced, -.01676 equal-long, -.03918 AUD/NZD;
all six simultaneous lower bounds <=0. No universal improvement,
no promotion or tuning. Illustrative 0.5% daily target exceedances
38/4/0 for the three baskets unchanged under conservative down-only
envelope (five additional reductions AUD/NZD, none other).
No executed trades, ROI or safe leverage inferred. Final exact
receipt reproduced. Plan SHA
93ad1b1289f4dadfbb3f177cc5b9b39928bf70a9c4d2ad456442c4452e715ea0,
summary SHA a25afbbc3a3557ce442bd182ab32e78c46f11ce3505b43cd151db0478473d4e1.
See institutional-programme/COVARIANCE_SHRINKAGE_REFERENCE.md.

Parent missing risk-reference API red; 11 new tests, 50 focused,
1,629 strict full passed / 5 skipped / 18 warnings. Compile, pip
consistency, wheel and diff passed. No new dependency; existing
optional ML backend. Wheel SHA-256
10a45cc49ec1100fc212a90b8c715f59ac43117fed62a4f5f63eb9b63cb693d2.
Exact v0.3.61 parent all four green: 52937442967 research,
52937442839 APEX, 52937442924 installer, 52937442867 media.
Candidate hosted exact-head checks pending. No protected prospective,
final holdout, broker or deployment action.

### R7/F52 — fixed causally fitted probability calibration, v0.3.63

Existing nested Stage 1 previously scored descriptive reliability only.
Now a separate fixed calibration protocol reuses purged partitioning,
bounded logistic/RF fit, base weight digests, scoring and fixed-bin
reliability. Three distinct ordered train/calibrate/outer intervals,
24h embargo on issue and label maturity, frozen base model verified
unchanged during predict; positive-slope regularized logit-sigmoid fit
only on later calibration labels, abstain constant/negative/insufficient
or deferred evidence. Raw/updated prevalence controls and all planned
denominators retained; no trading threshold tuning, promotion or live
calibration authority. Parent red 7 missing calibration cases, 9 new
total, 18 focused including existing nested tests.

Actual frozen ETHUSDT 2021 Jan–Oct H1 development archive (no Nov–Dec
lockbox files or protected observer access): 20 provider ZIP/checksum
pairs, 7,296 continuous bars, 912 funding events, 488 matched unique
outer proxy opportunities in 3 folds per base family, 976 scored
model-event records not independent trades. All calibrators fit.
Logistic raw/calibrated LL .685133/.686173, Brier .246129/.246553;
RF raw/calibrated LL .688449/.687416, Brier .247689/.247154, base
prior LL .686797. RF beats updated prior in pooled scores but only
one fold meets both controls; logistic zero folds. Lower ECE alone
did not establish better predictive skill. Neither passed gate.
Frozen predictions and scores reproduced exactly after defensive
base-weight mutation guard, no parameter reselection. Plan SHA
097463f41ddeb6f20ded5ba05a1f6bf68134912472fdb03f648782cabf45bfa3,
OOF SHA 8d85f7008996f43c1fff926e832d663fb552c6c715d2318c75117c832e05c986,
full final report SHA 8baa48fd62fe53875b5571d9bbb992a4651ae0b946b4549dd94f28e9281ade54,
summary SHA 6359c3883fef886e27a50a0bfd5237189fb9db99e71425a3bcfb0af08cb393e7.
See institutional-programme/FIXED_PROBABILITY_CALIBRATION.md.

1,638 strict full passed / 5 skipped / 18 warnings, compile, pip
consistency, wheel and diff pass. No new dependency. Wheel SHA-256
383f5f254a3f7e140851157a33e62dc111c63923ee4d6cc65eff88e1d079bc9b.
Exact v0.3.62 parent all four green: 52945611697 research,
52945611747 APEX, 52945611800 installer, 52945611721 media.
Candidate exact hosted checks pending. No broker/deployment,
prospective or holdout access.

### D3/D5 F53 — distinct Binance sandbox public preflight, v0.3.64

Existing supplied USD-M historical parser remains isolated from virtual
Spot testnet and USD-M demo data. New package CLI and diagnostic use exact
product-bound HTTPS GET time, exchangeInfo and five-level depth routes only;
no credentials, account calls, redirects/proxies, production fallback or
orders. Fail closed on invalid scope, duplicate JSON, clock/transport errors,
HTTP failure/rate limits, unavailable symbol, invalid filters/depth, crossed
book, exhausted request budget, or stale/future USD-M timestamp. Spot depth
transaction time is unavailable; no freshness assertion. Raw body hashes,
UTC milliseconds and observed filter/rate metadata retained without any
account or order authority; no ledger continuity or full order eligibility.

Actual public BTCUSDT source captures through normal cloud curl egress:
2026-12-31 11:59:01.544Z Spot, 11:59:10.240Z USD-M, six HTTP 200 responses,
normalized independently; direct Python verified TLS attempt had DNS
`gaierror -3`, so direct transport remains blocked. Exact stored bytes
replayed through final normalizer; every original common result identical.
Spot tick 0.01/step 0.00001/min notional 5 USDT; USD-M tick 0.10/step
0.0001/min notional 50 USDT. Spot freshness unknown; sampled USD-M T/E
clock predicate passed. Only sandbox observations, not production quotes,
profitability or actual account execution. Summary SHA-256
531faca6f690f294f394abcc1b4dee9dc0d1a1acf1caa92e78468244d7700e26.
See BINANCE_SANDBOX_PREFLIGHT.md and research/2026-12-31-binance-sandbox-preflight.json.

Parent red missing-module import; 22 new tests and 33 focused including
existing Binance parser/research tests; 1,660 strict full passed, 5 skipped,
18 warnings; compile/pip consistency/wheel/diff pass. No new dependency.
Wheel SHA-256 55f190b5e182363b7f20b85e31d512771147b38286371fd7929852952bf80119.
Exact v0.3.63 parent all four hosted CI passed: 52953919022 research,
52953918874 APEX, 52953918871 installer, 52953918995 media.
Candidate hosted CI pending. Account authentication, local direct receipt,
reset-epoch reconciliation, continuous streaming and actual fills unverified.
No broker orders, deployment, holdout or prospective access.

### F45/F54 — real public delayed-OI expiry source, v0.3.65

Official Deribit ticker OI is already underlying coin amount and always
reported eight hours late; separate exact measurement time absent. New
bounded public `deribit_options.py` receipt normalizer checks production
linear USDC BTC/ETH one-expiry metadata, exact unchanged inventory bracket
source clocks around every ticker, per-ticker forward/Greek/receipt and
source SHA; fail closed on stale/cache, missing, wrong or duplicate rows,
wrong venue/settlement/underlying, inverse/testnet, HTTP/provider/rate
failures or malformed data. Existing `options_exposure.py` shared algebra
and advisory `options_snapshot` runtime path, distinct delayed status,
not strict synchronized `observed_chain`. Fractional base-coin amounts
never multiplied again by contract size; no signed inventory or dealer
inference; no strategy vote, actual order, current/full-chain proof.
Reusable bounded public curl collector and offline digest reviewer; no
secrets, private endpoint, redirects, retry or production execution.
Capture CLI with curlrc disabled fixture-tested, not commissioned locally.

Actual read-only public configured cloud egress: 95 HTTP 200 responses
across BTC_USDC Jan4 (34 tickers, 37 receipts) and nearest Jan1 (56 tickers,
58 receipts). Jan4 initial end source clock did not cover tickers, later
actual inventory did; exact scope matched, all reported delayed OI 0 base
coins, gross measures zero in this expiry only. Jan1 had three ticker
source events after final provider inventory clock; refresh unavailable
(configured curl timeout), expiry rejected and no aggregate published.
No current aggregate exposure, positive edge or signed dealer evidence.
Exact raw manifest SHA Jan4 a09c8d34571d81610e5b3ec8e8d9b4a68f506f9f3fc3ba62498bbc566c4e158d,
Jan1 b85c8a0d9ac318386291f47ce43160b0b17ee3a2d96d23ff87c111d34aae579d;
Jan4 normalized snapshot SHA 678f5d79e5d206ff1c514e1a18aeaf0445baebeeb64200c7b5f30b9362a66cf7.
See DERIBIT_DELAYED_EXPIRY.md and research/2026-12-31-deribit-delayed-expiries.json
(summary SHA b6fa5350e0e3f8eeea7c76d780920149e23fa2ee05203eccf60b6f40cecf7e06).
Parent red missing module; 20 new cases, 103 focused, 1,680 strict full
passed, 5 skipped, 18 warnings; compile, pip consistency, wheel and diff
passed, no new dependency. Wheel SHA
efdb139f7e345ac7e129e7d4c2d835e8c6610d3b86cf9bdde746910748020914.
Exact parent v0.3.64 all four green 52961109467 research, 52961109609 APEX,
52961109333 installer, 52961109348 media. Candidate hosted checks pending.
Open F45: genuine depth/flow, current/full options chain and performance.
No holdout/prospective access, broker action or deployment.

### F53/F55 — Spot sandbox reset-accounting fixture, v0.3.66

Reuse existing TelemetryStore operational_events journal and transaction/hash
chain, no new schema or parallel ledger. Exact synthetic Spot fixture scope,
USDT virtual quote-cash only, UTC and finite decimal inputs, cumulative
complete history prefix and balance reconciliation. Missing/changed history,
unexplained balances or prior-epoch ticket reuse quarantine continuity;
previous accepted P&L preserved. An explicitly linked synthetic reset marker
must corroborate an unresolved observation, exact previous epoch and clean
baseline before a separate new epoch is started. Restart and old exact replay
are idempotent; no risk clearing, account/fill claims or order authority.
Actual broker/account records and prospective/paper result cohorts unchanged.

Executed fixture 1000→900 closed -100, then unexplained reload to 1000: old
loss preserved, continuous return null. Corroborated fixture reset new
baseline 1000 with no closed records, no invented +100 gain. Old exact
receipt replay unchanged; reused prior ticket quarantined. Five immutable
operational events, six review steps, zero broker/account records. Exact
fixture SHA be76d0d6e5f58da22c2f3d0d8f57a4d1ec80ae3dc85f4950560179661774a721;
see SPOT_SANDBOX_EPOCH_FIXTURE.md, research/2026-12-31-spot-reset-fixture.json.
Parent red 12 missing API cases; 16 new, 101 focused including recovery,
concurrency, tamper, independent risk/ledger, backup/staged restore. 1,696
strict full passed, 5 skipped, 18 warnings; compile/pip/wheel/diff passed,
no new dependency or schema. Wheel SHA
2dd56e53a19b786a96209e17de427e14a8db68d07acda7bf63902331401ac36c.
Actual Binance account and reset corroboration/holdings valuation/fees unverified.

Independent scheduled R4/F48 source follow-up (not strategy tuning): same
Impact scope 2026-12-29..2027-01-04 US/EU/GB/JP, source retrieval 14:06:21.021Z
compared with 08:00:10.215Z prior. 62 rows each, 55 EURUSD-relevant events,
10 reported differences, 5 prior revision fields, 4 observed prerelease
forecasts, exactly one paired observation: U.S. Initial Jobless Claims
13:30 UTC, earlier forecast 188 and later actual 188, paired difference 0,
prior 181 revised 182. First-print/publication/consensus independently
unverified. Natural Gas Storage scheduled 15:30 UTC, forecast -92, actual
not yet observed. Current receipt bf93c3873147bc16821694d904b207762d95a6672f64fdc94b9c8bd219f293ec,
archive SHA f0f2e0f52cc0bc55960d862a0120f99e6abfaa4029edf5340532ba3f65219511,
catalog SHA f950b2423a34f05d81fa85862edc21eda26a65892a54b3733b2754916a8137b1;
summary SHA f2bd16d2d3474dd4408036ec9d18e011ec397354020076a7842fdfa7e60400dd.
Reimport exact, two complete catalog records. See institutional-programme/
MACRO_CALENDAR_VINTAGES.md and research/2026-12-31-impact-prepost-claims.json.
No prediction, trade, or protected cohort access.

Exact v0.3.65 parent all four green: 52971141641 research, 52971141499 APEX,
52971141463 installer, 52971141480 media; candidate exact hosted checks
pending. No deployment, broker or real/demo execution.

## UI-A1 / F56 — workstation visual motion lifecycle (v0.3.67)

Owner request 31 Dec 2026: fluid flock-inspired APEX and resolution adaptation.
This increment is **motion lifecycle only**; preserve the existing 19 semantic
controls, task receipts, independent risk governor and backend polling. The
existing graph sampled reduced motion only at mount, ran an unbounded-in-time
animation loop, and had no explicit persistent calm preference. The existing
orb separately tracked reduced motion but not viewport or page visibility.

- One presentation-only preference (`ictsmc.apex.motion.v1`, local browser
  storage). Start static until observed; OS reduced motion always wins over
  selected Fluid. Storage failure leaves a functional session-only control.
- One network visibility predicate combines preference, OS media query changes,
  document visibility and intersection evidence. No intersection evidence means
  static decoration. The existing SVG instance cancels its frame loop, trace
  timers and particle objects without rebuilding focusable nodes. While calm,
  actual trace selection uses a static spoke highlight; no animation replay on
  resume. The contained 3D canvas is removed while paused; existing CSS motion
  stops, with the core ring, controls and task/status labels still present.
- Preserve keyboard focus across OS preference changes and restore SVG as well
  as HTML control focus on cockpit close. No backend writes or authorization
  changes arise from visual controls.
- `frontend/tests/motion-smoke.mjs` is included in the existing Windows APEX
  workflow. Production parent browser red: missing Calm control timeout; local
  candidate browser green covers dynamic OS preference, persisted calm, observed
  SVG mutation during fluid vs no mutation while calm, simulated document
  visibility transition, actual offscreen scrolling, keyboard/touch, and all 19
  controls. Backend status polling continues while calm. Local browser used
  temporary Chromium 158 from npm's @sparticuz/chromium (test only, no project
  dependency) because Playwright CDN was unavailable and system Chromium path
  lacked executable. Hosted Windows uses its existing locked Playwright tooling.

Next UI-A2: localized bounded flock-inspired motion around stable nodes, not a
second rendering system. UI-A3: responsive resolution/DPR, zoom/reflow, touch,
constrained GPU pixel budget, shared-layout transitions, monitor/portrait tests,
and measured performance. No 4K or physical-device claim from this slice.
Sources: [Boids](https://www.red3d.com/cwr/boids/index.html), [W3C motion accessibility](https://www.w3.org/WAI/WCAG22/Understanding/animation-from-interactions), [W3C pause/stop/hide](https://www.w3.org/WAI/WCAG22/Understanding/pause-stop-hide), [web.dev animation performance](https://web.dev/articles/animations-guide).

Verification: production Next build/type-check, zero-warning lint and three Node
contracts passed. New motion browser and existing full 19-cockpit production
loopback browser suites passed. Strict full Python suite: **1696 passed, 5
skipped, 18 warnings**; compileall, pip check and v0.3.67 wheel build passed.
An initial run correctly deferred six ML tests when temporary npm/browser
artifacts consumed disk reserve; cleared only our temporary download cache,
observed training budget permitted again, reran unchanged full suite. No
resource-guard weakening, broker orders, deployment or local PC modifications.
Exact draft PR hosted checks remain the acceptance gate.

## F45/F57 — sampled USD-M production depth and matched trade window (v0.3.68)

Use the existing footprint and dataset catalog without new authority or an order
book engine. Direct Binance public HTTP probe timed out; Binance public MCP
provided five local source receipts, including a duplicate snapshot, two distinct
exchange transaction timestamps and two trade pages. Require exact scope, bounded
clock, strictly sorted uncrossed depth, monotone update IDs, matching top-N, raw
payload consistency, contiguous aggregate IDs, strict interior window and explicit
continuation past saturated boundary. No independently verified feed completeness
or diff-depth sequence, no passive queue proof. Actual BTCUSDT USD-M window
8.595 s, top 20 each: displayed bid/ask 13.237/10.706 then 7.841/9.562;
1,121 aggregate records in bracket and 879 excluded; buy 75.964, sell 123.769,
delta -47.805 base units, normal equals total in window. Existing reversal proxy
abstains on sequence ambiguity. No edge, trade or execution permission claimed.
Exact raw capture and local replay hashed in
`docs/research/2026-12-31-binance-depth-tape.json`. Same capture reimport identical
catalog receipt, one metadata dataset. Full mechanism `docs/USDM_DEPTH_TAPE.md`.
Parent red missing reviewer; 26 new unit cases and 52 focused tests pass;
strict full **1722 passed, 5 skipped, 18 warnings**, compileall and pip check
pass. No new dependency/schema. Hosted CI is the separate acceptance gate.

### R4 independent follow-up: Natural Gas Storage (not protected cohort)

Impact source 62-event archive observed at actual 2026-12-31T15:58:24.001Z,
after provider-scheduled 15:30Z. Same coverage and prior receipts. Earlier
forecast -92 observed at 14:06:21.021Z; first observed actual -79, difference
+13 in provider's reported units; previous -101 unchanged. No independently
verified official release clock/first print or direction inference. Exact
macro vintage archive reimport idempotent (three catalog rows); evidence
`docs/research/2026-12-31-impact-prepost-gas.json`. Target observed; stop specific
polling. This is scheduled read-only independent development, no prospective
cohort access, no trade, no risk or execution authority.

## F58 — ICT-SMC Command Center product identity (v0.3.69)

Owner direction 31 Dec 19:00 CAT: original author reportedly objected to using
its name. The product remains ICT-SMC Quant Trader / ICT-SMC Brain v3.0; its
interface is ICT-SMC Command Center, not the upstream brand. This is a product
identity change, not a legal clearance finding or a change to broker permissions.

- Audit found the former brand in the SVG accessibility label, standalone core
  label, dormant interactive orb label and Windows installer/readiness messages.
  Centralized frontend product/title/network/core constants, updated command
  center heading, page metadata, native window title, installer progress/error
  text and active documentation; existing 19 controls/routes and visible
  evidence semantics unchanged. New product test checks rendered title, heading,
  accessible names, visible text and navigation on desktop and narrow viewport.
- Preserve original MIT copyright notice and attribution bytes. Pinned upstream
  `RubenM1990/APEX-UI` at `a8732fad1078a809cadfa810cb0d89cf4445dbed` has the same
  MIT notice as `frontend/LICENSE` (Git blob `31bfda20a8197630d8672e92080b4b7b5fd1e6ed`);
  `frontend/CREDITS.md` is unchanged (Git blob `4ad14a075f8e8e3e1abbc7f75b498dd194026d8c`).
  Attribution is not endorsement. The upstream credits contain unresolved placeholders
  for exact 21st.dev component author links; preserve the credits and track provenance
  separately rather than inventing it. No renaming historical upstream references,
  CI identity, source filenames, CSS/DOM selectors, local motion preference storage
  key, or historical log name; these are compatibility/attribution, not branding.
- Parent production browser title test red and two exact Python installer/readiness
  messages red. Candidate production build/typecheck/lint, three Node contracts,
  branding and motion browser smokes, actual loopback existing 19-cockpit suite,
  34 focused installer/desktop regressions passed. Browser used temporary test-only
  Chromium 158 from the npm package used in prior cycle; project lock unchanged.
  Actual Windows hardware/user installation is still not commissioned. No broker
  order, risk or deployment change. Next: resolution adaptation and flocking.

Strict full **1724 passed, 5 skipped, 18 warnings**; compileall, pip check,
v0.3.69 wheel build and staged diff check passed. Exact hosted CI pending;
required workflow identity remains historically named to preserve gate continuity.

## F60 / UI-A3a — readable chart and responsive viewport reflow (v0.3.70)

The prior F58 branding commit passed all four hosted workflows. Concurrent
F59 risk-reconciliation commit `0df7c780e8f8882b728969f9fd9dbcbcbe0cfab8`
also passed all four; it is preserved as the exact parent of this change.

- Reproduced in a production browser at 320 CSS px, DPR 2: the historical
  candlestick price axis rendered 12-unit lettering at **4.41 CSS px**.
  The shell itself already reflowed. Fix the existing chart, not a new widget:
  keep its 800-unit SVG at least 800 CSS px wide inside a locally scrollable,
  keyboard-focusable labelled region, with the latest data and price scale
  initially visible. Home/End scroll horizontally; selecting a candle does
  not move the reader. A new load or explicit bar-count change starts at the
  latest candle. No chart data, time, strategy, or authority changes.
- Parent browser regression failed at 4.41px; candidate passed the minimum
  12 CSS px price-axis assertion, initial latest position, keyboard Home/End,
  and shell reflow at 320, 360, 768, 1024, 1920, 2560, 3840 and 640 CSS px
  widths, including portrait-to-landscape-to-portrait viewport resizing.
  Opened all 19 cockpits at 320 and 640 px; no outer horizontal overflow,
  close controls accessible, no API mutations in the new test.
- Next.js production build/type checking, strict lint, three contract tests,
  branding, shared motion, and existing 19-cockpit actual backend loopback
  browser suite passed. Added new smoke to existing required Windows workflow.
  Local headless Chromium (DPR 2) is not a physical Windows/Android/iOS/Linux
  monitor test or a complete GPU/DPI/zoom qualification. Full adaptive GPU
  rendering, physical monitor/zoom acceptance and flock motion remain open.

Strict local full regression: **1731 passed, 5 skipped, 18 warnings** (Linux
with optional extras), compileall and pip check passed. Wheel build
`ict_smc_quant_trader-0.3.70-py3-none-any.whl` SHA256
`0b1f4a6c54b7e925ebb3766b670b9eedf7b62c2bb8d0c346013a0395a64c347f`.
Exact hosted CI pending. No deployment, order authority or broker change.

## F62 / UI-A2 — anchored flock-inspired interface motion (v0.3.71)

F60 passed all four hosted checks. Preserve the separately authored, green
F61 paper-limit cancellation reconciliation commit
`a62617475418744a2459dadcd43dd516f5123f8a` as the exact parent.

- Apply [Craig Reynolds' original boids principles](https://www.red3d.com/cwr/boids/)
  to the existing SVG decoration using local repulsion, neighboring velocity
  matching, and attraction toward neighboring positions, plus a home spring,
  damping and pointer attraction. No additional animation library or rAF loop.
  This is an anchored adaptation, not unconstrained flock dynamics or a
  guarantee of collision-free paths.
- Replace random ambient spoke motes with three deterministic four-particle
  clusters inside fixed graph anchors. Limit each particle to 8 viewBox units
  from home, speed 18 units/s, step at most 50ms, and 26-unit neighbor radius.
  Pointer attraction is cosmetic; active motion also uses the existing
  verified-task activity state. At idle the decoration settles to its home
  positions and does not write particle transforms until re-engaged. Calm,
  OS reduced motion, and offscreen/hidden state reuse the existing motion
  controller and reset decoration; listeners are scoped and removed on cleanup.
- Real observed task-path animations remain separate. Semantic nodes, labels,
  hit targets, price/risk controls, keyboard order and backend polling are
  unchanged. The caption explicitly distinguishes decoration from observed
  task paths. No model, forecast, financial, execution or permission claim.
- Parent production browser failed because no bounded flock existed.
  Candidate browser verified all 12 particles, idle stability, pointer-induced
  continuous displacement and return, reduced-motion override, fixed 19 node
  targets, focus restoration, no page errors or API writes. Two new pure
  contracts exercised deterministic bounds under frame gaps, local separation,
  alignment, cohesion, cross-cluster isolation and idle convergence. Five
  contracts, strict lint, production build/typecheck, shared motion, branding
  and viewport tests passed locally. Native physical GPU/DPI/60fps performance
  and cohesive panel transitions remain separate acceptance work.

Existing production 19-cockpit loopback browser suite passed too. Strict full
**1733 passed, 5 skipped, 18 warnings**; compileall, pip check and wheel build
passed. Wheel SHA256 `80888e37a4ed7a9ff39538c63b704e45ca565d509a727c55486332fd24f5f0d8`.
Exact hosted CI pending. No broker orders, execution authority or deployment.

## F63 — chronological HTF POI → sweep → MSS → FVG receipt (v0.3.72)

F62 exact prior head passed all four hosted workflows. User's 31 December
video summary supplies a bullish four-step checklist with D1/H1, H4/M15
and H1/M5 mappings; bearish symmetry, fixed review windows and 50% FVG
depth are explicitly development choices, not claims about the video.

- Reuse `entry_context` validated FVG/OB lifecycle and `structure_context`
  confirmed pivots, CHoCH and displacement-confirmed MSS. Extend existing
  structural descriptors with specific pivot, reference window, confirmation
  receipt and event-open lineage; add swing-reclaim descriptors distinct from
  external rolling-range sweeps. No separate swing, FVG or MSS detector.
- `poi_sequence.poi_entry_sequence` links already-available higher zone
  containing the lower pivot/tap, confirmed pivot known before the later
  sweep, reclaim confirmed before MSS candle closes, and MSS received before
  the immediately subsequent third FVG candle closes. A two-second ordinary
  receipt delay passes when causal, without inferring intrabar ordering.
  Evaluate only after complete gap receipt; no earlier fill. Fixed development
  windows: 64/113 LTF/HTF closed-bar suffixes, six recent FVG bars and at most
  six sweep-to-MSS bars. No interpolation across gaps. Require same instrument
  and venue, exact timeframe mapping and fresh receipts. Reject stale or late
  prerequisites, ambiguous dual sweep, separate/ambiguous POI lineages,
  breached/fully mitigated higher zone even while the higher candle is open,
  subsequent sweep-extreme breach, and already reached midpoint.
- Confirming FVG and its linked OB are one family. Stable sequence digest
  binds scope, pair, direction, POI source, pivot/sweep/MSS opens and FVG source.
  Output is an unfilled hypothetical midpoint and sweep extreme, not a quote,
  executable stop, size or order intent. Spread-aware stop buffer, gross/net
  2R target, actual quote-side fills, session-specific performance and
  independent validation are separate next steps. No changes to baseline
  alignment, M1 precision, opening-range, risk governor or execution modes.
- Existing top-down diagnostic includes three pair receipts and Command Center
  Trading Strategy cockpit projects qualified values or explicit abstentions.
  M5 must be supplied; never synthesize it from M15. Already-reviewed bundled
  BTCUSDT M15 dataset (11,136 bars; archive receipt assumptions, not prospective)
  at its last receipt: D1/H1 abstained (no causal displacement MSS), H4/M15
  abstained (no recent active FVG), H1/M5 abstained (missing M5). No trade or
  profitability claimed. NASDAQ and gold executable historical data and
  preregistered cost-aware replay remain outstanding.
- Parent diagnostic failed missing sequence. Candidate synthetic six mirrored
  mapping cases plus latency/scope/chronology/ambiguity/staleness/wick breach
  and midpoint touch regressions passed; 35 focused existing and new tests.

Production frontend build/typecheck, strict lint, five Node contracts, and
the existing actual 19-cockpit loopback browser test (including new POI
review) passed. Strict full **1747 passed, 5 skipped, 18 warnings**;
compileall, pip check and wheel build passed. Wheel SHA256
`64343155b88ba378d74993ad052bb7f8939711284e884463fbd48ef4b9ca8cdd`.
Existing flock smoke intermittently exceeded its 8-second settle check twice
on this cloud computer (once with Python tests running, once serially).
Diagnostic and unchanged serial rerun passed; no failure threshold was
weakened. Keep this as a timing-resilience follow-up, not proof that the
device or physical frame rate is qualified.
Unchanged serial viewport-reflow browser test passed as well. Exact hosted
CI pending. No actual orders, fills, model promotion or deployment.

### F64 — quote-aware POI protection geometry (v0.3.73; 1 January CAT)

Parent v0.3.72 exact `a8e591c04b4e1d2b6d4091337638bf3af239f774`
passed all four hosted PR workflows (research 53038946999, existing Windows
browser 53038947019, installer 53038946987, quarantined media 53038947051).
This verifies the structural implementation, not strategy profitability.

Fixed development rule before evaluation: reuse the existing canonical
POI/sweep/MSS/FVG sequence, its FVG ATR, `TimedSpreadQuote`, spread cap
and `protection_plan.plan` (which calls `stop_proposal`). Evaluate the
50% midpoint as a hypothetical executable-side limit, only when both
bid and ask remain on the pre-retracement side. Quote event/receipt
must follow sequence availability and not exceed decision time;
same instrument/venue, at most five seconds of quote age. Source ID,
file hash, quote sequence, and archive versus observed receipt basis
are preserved. Explicit positive maximum spread in price units and
finite nonnegative additional round-trip fee/slippage assumption (bps)
required. A default candle-only diagnostic explicitly abstains.
No quote-path continuity or authentication claim is made.

Use the greater of 0.25 FVG ATR and the declared maximum admissible
spread as stop buffer outside the sweep extreme. The fixed gross
target remains 2R; after quote-side threshold semantics, additional
cost C is charged once per hypothetical round trip, with
net reward/risk = (2R − C)/(R + C). The separate net-2R target distance
is 2R + 3C, not a change in target or expected return. Reject
nonpositive/impossible geometry, unfavorable costs or missing evidence.
No lot size, reservation, fill, broker permissions, changes to baseline
alignment, or execution authority; top-down receives optional quote and
cost inputs only. Costs are scenarios, not measured broker friction.

Synthetic mirrored M15 cases: entry 101/119, stop
97.182913/122.817087, gross target 108.634173/111.365827;
with assumed 6 bps additional friction, net ratio 1.9531/1.9449,
respectively. These are geometry examples, not trading results.
No historical quotes, prospective receipts, or sealed holdout accessed.
Next stage must freeze expiry, continuous quote coverage, adverse gap
and limit-touch rules, reuse existing quote replay/order simulation
semantics, then evaluate prior-viewed development XAUUSD data and
independently sourced NASDAQ (not yet qualified).

Parent red: exact parent does not accept quote input. New 12 contract
tests, 29 focused passed; full strict **1759 passed, 5 skipped,
18 warnings**. Compileall, pip check, wheel build passed; wheel
SHA256 `93d6c6a8e7d7fec26d34a0dfceeb17c4bc1d21a0bacfc1e56cfa81db23184c6f`.
No frontend or dependency changes. Hosted exact-head CI pending.

### F65 — POI quote-side pending-limit replay (v0.3.74; 1 January CAT)

Exact parent v0.3.73 `7ab24dd482d69439b6a63c74232e5816e6fc42fe`
passed all four hosted PR workflows: research 53046171037, Windows
media 53046171115, existing browser 53046171062, installer 53046171050.

Fixed development protocol before evaluation: extend the existing
`quote_exit_replay` module, not the live/paper runtime or baseline.
Recompute the canonical protection receipt from its original scoped
quote and reject a changed geometry. One lower-timeframe bar is the
pending limit lifetime; four lower bars from decision is the position
horizon. Same source, instrument, venue and receipt basis; event and
receipt strictly later than decision/previous observation, gap and quote
age at most five seconds. Within-file source sequence increments by one;
a new file starts at zero and cannot reappear. Same-millisecond events
are explicitly rejected rather than reordered. This is bounded observed
coverage, not proof of complete venue history or actual client latency.

Pending expiry precedes touch, and a pre-entry sweep breach or spread
veto withdraws. Use the existing canonical executable-side limit test
with strict penetration, hypothetical entry at the limit (no favorable
price improvement). Only subsequent quotes can trigger exits: stop
priority at observed adverse liquidation side, strictly penetrated target
at fixed target, then horizon liquidation, using existing protection
crossings. Missing/invalid coverage or incomplete path is unscored; no
artificial return. A withdrawal or expiry does not count as a trade.

Separate base, doubled additional fee/slippage, and doubled symmetric
bid/ask spread scenarios hold the plan fixed. A stressed anchor that
fails existing cap/entry-side checks is unqualified. Additional assumed
cost C charged once; net R uses planned risk plus C as denominator.
Not a claim of filled orders, executable depth or measured broker costs.

Parent red missing replay entry point; candidate 14 new synthetic
contracts, 44 focused tests passed (mirrored entry/target, adverse stops,
expiry, scope, gaps, cost/spread stress, strict equality, same-ms ambiguity
and late receipt). Full strict **1773 passed, 5 skipped, 18 warnings**,
compileall, pip check and wheel build passed. Wheel SHA256
`dd42800c671535a4ecdae13b39105fe4169a5c96d9782ab81caf7ce1f0d91ed8`.

Previously examined HistData XAUUSD January/July 2024 bid/ask archives
are still present and verified against the previously registered SHA256
checks (5b73733b… and cec29b35…; clock review df5f9c39…).
No strategy replay or historical performance results computed in this
cycle. Before evaluating those development-only assets, freeze the
bar construction, fixed spread/cost assumption, decision opportunities,
deduplication, scenario denominator and coverage/chronology policy.
NASDAQ executable quote archive still unverified. No protected
prospective or holdout access, strategy promotion, orders or deployment.
Exact hosted CI pending.

### F66 — fixed Gold POI historical quote evaluation (v0.3.75; 1 January CAT)

Exact v0.3.74 parent `f8947509817dd13c061815240c4acf90d6630e60`
passed all four hosted workflows (research 53053292941, existing browser
53053292896, optional media 53053292788, installer 53053292846).
The frozen pre-evaluation plan
`docs/research/2027-01-01-poi-quote-development-plan.md`
SHA256 `ba121a614d6e5ea809db517757d1f4db48e442c4b3943c6fe96dcd0dcfe5c801`
uses exact previously reviewed January and July 2024 HistData XAUUSD
bid/ask archives and the existing clock normalization. All three POI
pair mappings use a complete calendar-close grid, fixed 60s M5 bid
coverage, no forward fill, canonical strict UTC higher aggregation,
first unique sequence and fresh quote <=5s, common nonoverlap window.
Base additional cost 6bps and max spread 2bps of midpoint, separate
2x cost and spread and combined stress; no parameter selection. Results
are prior-viewed development observations, not independent verification
or broker-native daily candles. No real order authority.

Actual quote counts: January **3,062,220**; July **5,682,739**;
total **8,744,959**. Covered M5/M15/H1/H4/D1 bars: January
6,032/1,991/479/107/0, July 6,273/2,069/495/114/0.

| Pair | Calendar closes | Missing lower bar | Structural abstention | Qualified sequences |
|---|---:|---:|---:|---:|
| D1/H1 | 1,488 | 514 | 974 | 0 |
| H4/M15 | 5,952 | 1,892 | 4,060 | 0 |
| H1/M5 | 17,856 | 5,551 | 12,305 | 0 |
| Total (overlapping pair grids, not independent bets) | 25,296 | 7,957 | 17,339 | 0 |

D1/H1 had no complete UTC D1 bars; H4/M15 never had qualifying
contiguous warmup (4,026 stale/discontinuous/warmup; 34 missing context).
H1/M5 evaluated 2,942 sufficiently covered structural contexts:
1,979 no recent active FVG; 607 no active higher POI; 356 incomplete
causal sequence. Other H1/M5 closes lacked warmup/context.
No sequence reached the quote-protection/replay step in actual data.
All four scenarios have **zero hypothetical closed trades**, so
profit factor, win rate, and mean return are undefined, not zero.
No evidence of profit or loss; the source and continuity limitations
must be addressed through verified instrument/venue trading calendars
or independently obtained native bars, not simply relaxing the gates
or tuning to this prior-viewed sample.

Full row report is retained outside the public repo, SHA256
`e9e094a6e03247f756094e70bb19a400c4d984775db80c09743522d6d3edf73e`;
tracked summary `docs/research/2027-01-01-poi-quote-development-summary.json`
SHA256 `7dea9975a20bd23ff275ffdae924898846d4898ce61d738eb09c1d196a59591f`.
Counts independently recomputed from rows, source/clock/runner/detector/
replay/protocol hashes checked; no holdout, protected receipts or new
broker data accessed. Actual NASDAQ quote source remains unverified.

Red exact parent absent driver; **11 new fixture contracts, 55 focused,
1,784 strict full tests passed, 5 skipped, 18 warnings**. Compileall,
pip check, wheel build passed; SHA256
`d45acc0ec8dce5c55985669f82692a0b3baef07123743ca0b99801c9582c80f1`.
No dependency/GUI or main execution changes; hosted CI pending.

### F68 — dated quote-calendar gap attribution (v0.3.76; 1 January CAT)

F66 and intervening F67 entry-fee fixture risk repair
(`54784727b36913435d41a6c6d71d9487614ceaa7`) both passed all four
exact hosted workflows; 40 engineering sprint submilestones verified
before this change. This engineering count is not a trading-readiness score.

Authoritative source review: [HistData FAQ](https://www.histdata.com/f-a-q/)
documents fixed EST timestamps, bid/ask availability in Generic ASCII
tick files, and warns that quote gaps may reflect normal pauses or sparse
activity. It does not identify dated opening/closure intervals for the
specific underlying XAUUSD quote feed. The archived file provenance
does not establish an executable broker's calendar. MetaQuotes
[quote sessions](https://www.mql5.com/en/docs/marketinformation/symbolinfosessionquote)
and [trade sessions](https://www.mql5.com/en/docs/marketinformation/symbolinfosessiontrade)
are distinct symbol-specific weekday schedules, not historical holiday
or effective-date evidence. The [official MQL5 book](https://www.mql5.com/en/book/automation/symbols/symbols_sessions)
describes sessions extending beyond midnight and server timezone
dependence. Current weekly schedules cannot be projected backward to
2024. Generic FX liquidity windows, a futures exchange's calendar,
or observed quote silence cannot certify this feed's closures.

Added a bounded advisory review over the canonical exact-hash
`ArchiveQuotes` from F66. It partitions >60-second observed gap spans
against caller-reviewed, dated UTC quote-calendar intervals with exact
instrument/venue/source scope, HTTPS provenance and SHA256, and
availability no later than the interval start. Conflicting intervals
reject; a quote inside a supplied closed interval invalidates that
interval's closure attribution. Explicit open intervals yield
expected-quotes-missing, not a confirmed outage; missing evidence
remains unknown. Leading/trailing/empty-archive coverage is distinct;
observed millisecond endpoints excluded. No strategy eligibility
relaxation, interpolation, risk change, forecast, trading authority or
re-run of the frozen POI protocol. Caller provenance is not independent
attestation.

Actual gap review of the same two prior-viewed archives, **8,744,959
quotes**, using the previously cross-reviewed America/New_York conversion and archive hashes (January matches fixed EST; July differs):

| Month | Internal gaps | Leading gaps | Unknown absent span (ms) |
|---|---:|---:|---:|
| 2024-01 | 38 | 1 | 859,885,049 |
| 2024-07 | 48 | 0 | 784,901,625 |
| Total | 86 | 1 | 1,644,786,674 |

87 gaps, roughly 456.9 hours of elapsed gap spans, **all unknown**
(calendar unavailable). Not measured downtime or missed trading time.
No claim of verified scheduled closures, outages, complete native
bars, or empirical edge. Full row receipt SHA256
`3f1a7deaf75f263f2aeff4b380fc8e625f9688005c03765538fa013858cc9506`.
Counts and partition conservation independently checked.
Summary `docs/research/2027-01-01-quote-calendar-gap-summary.json`.
Next obtain dated venue-specific quote calendar or independently
sourced native XAU/NASDAQ bars and execution-quality quotes; provider
HistData lists NASDAQ 100 as NSX/USD, not proof of actual broker parity.
Do not rewrite F66 or infer market-open/closed from the missing data.

Exact parent red (diagnostic entrypoint absent), 15 new contracts,
40 focused tests, 1,808 strict full tests passed / 5 skipped /
18 warnings; compileall, pip check and v0.3.76 wheel passed.
Wheel SHA256 `fdfe5dde118a7ab6caafb3f24530302cb05ce04a64b9f920091d0196b8df112e`.
No new dependencies. Hosted verification pending.

### F70 — Nasdaq historical bid/ask archive coverage (v0.3.77; 1 January CAT)

F68 exact `edf1264640e438d9dd37defc63375e3c2b54d524` and intervening
F69 `048e9b26b6d5445317dcc28e74c3c4323aace559` both passed all four
hosted checks; 42 engineering submilestones verified before this change.
F69 rejects entry-time stop/target crossings in hypothetical market-entry
replay before scoring any outcome.

Retrieved the official [HistData NSX/USD January 2024 Generic ASCII tick
archive](https://www.histdata.com/download-free-forex-historical-data/?/ascii/tick-data-quotes/nsxusd/2024/1)
and separate provider status report. Status bytes exactly match the ZIP
member. Instrument is the provider's USD Nasdaq 100 series, not an identified
broker's CFD or exchange futures contract. Preregistered diagnostic
`docs/research/2027-01-01-nsx-coverage-plan.md` SHA256
`2ae0599b0a285dc3dd434f5a690a24903b452b41a01839a504c197c9a83cc581`
before archive parsing. Explicit fixed EST in January matches New York
civil time then; no summer generalization. The earlier Gold July archive
used the independently compared New York clock, not fixed EST; its F66
and F68 results remain unchanged.

Archive SHA256
`a05577d423f8ae81d36d203fb435eac7a6997b7377d52d843722e022cd1d2ce4`;
status SHA256
`d96684d2643f66d31ccc500778c4924fe83886b22d86eb71bd0c7038101ce162`.
Bounded source reader checked archive hash, member names and sizes,
finite positive bid/ask, noncrossing, strict chronological millisecond
sequence and explicit month. No extraction, imputation, inferred
volume or guessed venue. Reused canonical ArchiveQuotes, strict F66
bar eligibility and F68 gap attribution with no changes to either.

**Actual 3,842,347 valid bid/ask records**. UTC first quote
2024-01-01 23:00:00.666, last 2024-02-01 04:59:53.037.
Strict completed bid bars M5 5,857; M15 1,937; H1 462; H4 107; D1 0.
Quote-weighted spread median 0.914871 bps, p95 2.113193 bps,
maximum 5.089336 bps (not execution costs).
24 >60s gap spans (23 internal, 1 leading), 914,493,739ms entirely
unknown: no exact dated quote calendar, not measured outage. Partition
sums verified. Full row report SHA256
`3a9907c9a50f5eb5f751b1b0e6b32d7157db2223fa8cdeebb075f3aeadf46b8a`;
tracked summary
`docs/research/2027-01-01-nsx-coverage-summary.json`.

Independent checks: TickerLayer US100 one-minute requests for Jan 5 and
Jan 5–6 returned zero bars, so the predeclared clock-alignment comparison
is unavailable, not a failed numeric correlation. Actual independent
Dukascopy XAUUSD and USATECHIDXUSD 2024-01-05 13:00 UTC downloads each
returned HTTP 429; stopped, no decoding or circumventing. Their
[official instrument documentation](https://www.dukascopy.com/swiss/english/cfd/range-of-markets)
identifies the US 100 Tech CFD as a separate instrument. Independent
executable bid/ask parity remains unverified. No trading tests,
tuning, paper executions or holdout access. No profit claims.

Exact parent red (scope-bound reader absent); 10 new contracts, 42
focused tests, 1,820 strict full tests passed / 5 skipped / 18 warnings.
Compileall, pip check and wheel build passed, SHA256
`a7ebdb4cbe67bc3888380fb65657832eebeee305e4e08a8ebc42c90a83c44285`.
No dependencies or execution routes changed; hosted CI pending.

### F62a recovery / F71 — bounded flock return under low frame cadence (v0.3.78)

F70 exact `5a79ee177b543d4100a1811013ae961b38ff2d1c` passed all four
hosted checks (43 verified engineering submilestones before this fix).
Prior intermittent flock settle failures were retained rather than
classified as resolved after an unchanged rerun.

Reproduced the failure on the exact F70 parent production build:
normal browser test passed; controlled 400ms native rAF callback
delay during idle return caused the original **8-second** target-position
assertion to time out (8,489ms wall including test overhead).
Observed 34 callback intervals, median 433.316ms, max 999.960ms;
one actual pointer-leave event, motion enabled. The pure 2.5fps
contract also failed: after 20 x 400ms intervals the original code
still displaced a particle by 0.163169 SVG units. Root mechanism:
the existing 50ms integration cap discarded most elapsed time when
returning home at low frame cadence.

Keep the existing single frame loop and engaged-motion 50ms clamp.
Only when pointer and task engagement are absent, integrate at most
250ms of actual elapsed time in up to five equal steps of at most
50ms, with the same spring, damping, speed/excursion limits and
settle epsilon. Paint once per actual frame, not per substep. Large
gaps remain bounded. The prior explicit Calm/reduced-motion/offscreen/
hidden reset, trace integrity, fixed 19 hit targets, focus and
backend authorization remain unchanged. Transition-only diagnostic
attribute indicates anchored, returning, pointer-active or task-active;
no coordinates, data content or external telemetry exposed.

Exact same controlled candidate test: settled in **1,858ms**, 10
callback intervals, median 416.698ms, max 433.330ms, one actual
pointer-leave, enabled, anchored. Six Node contracts passed including
deterministic constrained return, capped large/invalid elapsed and
existing physics. Original 8s bound, no changes to its timeout or
coordinate equality. Normal production flock passed. Native headless
Chromium 158 test fixture artificially delays actual callbacks; these
measurements do not establish hardware FPS, GPU throughput, device
DPI accuracy or universal performance. Physical rendering remains a
separate qualification gate.

Production Next build/typecheck and strict ESLint passed. Actual
serial loopback flock, motion, eight-width resolution, branding,
all-19-cockpit command center suites passed, including no writes
from presentation, focus, keyboard/touch and backend fixture tasks.
Full Python 1,820 passed / 5 skipped / 18 warnings; compileall,
pip check, wheel SHA256
`10c31865875572b9d00b0af0ffe51717450330a9df642973e133524503846d50`.
No dependency or API/risk/strategy change; hosted CI pending.

### F72 / UI-A3b — bounded decorative framebuffer adaptation (v0.3.79)

The existing R3F canvas used a [1, 1.5] DPR range and measured the
transformed visual box, not the 900px layout dimensions. Actual
parent production WebGL2 at 1440×900 CSS pixels had a 530.36px
visible square, 530×530 backing pixels at device DPR1 and 795×795
at DPR2. The former matches the display demand; the latter is
below its 1060px physical-pixel demand. Do not multiply the stage
scale twice or treat the 900px layout width as displayed width.

For the contained decorative orb only, measure untransformed layout
size (R3F resize offsetSize), and derive a numeric renderer DPR
from scale × device DPR × stage size, rounded down and bounded to
90–840 backing pixels per dimension. The 840px cap preserves the
former theoretical maximum for the actual Command Center shell
(560px maximum network height, 60% core height, 540→900 stage
conversion, 1.5 renderer DPR), not a universal GPU performance
claim. Small stages get a proportionate buffer; high-density
displays may get more detail within this single capped allocation.
The SVG, text, controls and underlying API/risk state are not scaled
or modified by this setting.

Window resize and a rearmed resolution media query update density
without a polling timer, following
[MDN devicePixelRatio](https://developer.mozilla.org/en-US/docs/Web/API/Window/devicePixelRatio)
and [R3F Canvas](https://r3f.docs.pmnd.rs/api/canvas).
In actual Chromium CDP emulation a DPR-only change 1→2 changed the
resolution match but emitted neither a media-query change nor
resize, leaving the initial candidate buffer 530 until a one-pixel
viewport resize delivered resize and updated it to 840. Retain
that failure. The existing visible frame loop checks density at
most twice per second and updates React only on a discrepancy
with observed density. No new timer/frame loop; the existing
Calm/reduced-motion/offscreen/hidden/context-loss lifecycle remains
in force. No network/device telemetry or API writes.

Actual production SwiftShader WebGL2 drawing buffer and canvas backing
size matched all seven observations: 1440×900 DPR1/2/3 =
530/840/840px sides; 1920×1080 DPR2 = 840px; 640×900
DPR2/3 = 787/840px; return to 1440×900 DPR1 = 530px.
All actual contexts remained non-lost; at 640px the CSS square
was 393.75px, so DPR2 obtained its 787px physical-pixel budget
without exceeding the capped 705,600 backing pixels. Reduced
motion unmounted the canvas and controls remained accessible,
with zero API writes/page errors. Test uses Chromium headless
software rendering and CDP density emulation, not physical
monitor, VRAM, frame-rate or multi-monitor qualification.
Seven deterministic Node contracts passed; the new browser
test is part of the existing Windows integration workflow.

The remaining production browser suites passed unchanged: flock
(constrained callback return 2,298ms within the original 8s gate),
motion, viewport reflow, branding and all 19 cockpit/backend
fixture flows. Immediately after browser teardown, the first
strict Python run had three desktop port fixture bind failures
(EADDRINUSE) before host code ran; 1,817 passed, 5 skipped.
Do not attribute these to the renderer or suppress the failures.
After the ports released, unchanged local preflight and all 12
desktop-port tests passed. Full strict rerun in a separate clean
command is required before publication.

Clean full rerun: 1,820 passed, 5 skipped, 18 warnings; compileall,
pip check and wheel build passed. Wheel SHA256
`4bce45e3236795c44fd16b3a9c1f5906c769755e6e9765ea2092ceccc0f6edfe`.
No dependencies, lockfiles, strategy/risk/authorization, broker
or deployment change. Hosted exact-head CI pending.

### F73 / F34 recovery — finite capital-preservation diagnostics (v0.3.80)

The fitness audit's previously unexercised standalone capital preservation
module was inspected against exact v0.3.79. No runtime import or consumer
of its two functions was found; the existing independent governor and
canonical risk analytics remain unchanged. This is not a newly activated
sizing path or a second authorization system.

Reproduced on the parent using finite inputs: subnormal positive loss R
yielded infinite full Kelly while reporting a positive shadow risk ceiling;
summing two 1e308 losses yielded infinite expected shortfall; 10 observations
at confidence 0.9 incorrectly failed the one-observation tail-mass gate.
Malformed types caused TypeError/OverflowError or silently accepted booleans.
Thirteen of 49 new regression checks failed on the parent.

Validate finite real values (not booleans), normalize conversion failures to
ValueError, preserve the original cap/abstention rules and use exact rational
intermediates for the binary-payoff Kelly diagnostic in proposed-risk units.
Reject an unrepresentable positive full Kelly rather than publish Infinity or
NaN. Equal subnormal payoffs at p=0.5 now give zero edge, and negative edge
still abstains. Keep the same stress budget and leverage checks, without
altering the adaptive or hard-governor models. Tail confidence uses the decimal
spelling of the supplied finite float; the worst empirical tail still
requires at least one full observation, with fractional next-observation
weighting and signed losses (gains may be negative). Exact accumulation
avoids overflow of a representable average. No confidence threshold relaxation
for a genuinely greater confidence value; no new dependency.

49/49 targeted checks passed; branch coverage measured 44/44 statements and
14/14 branches for this module. Cross-check in the shared domain against
existing risk_advanced fractional_kelly (unit adjustment for loss R) and
historical_tail_risk. All 87 focused risk tests passed; strict JSON output,
finite extreme values, all caps, malformed inputs, negative edge, and
signed empirical tails exercised. This is descriptive diagnostic evidence,
not deployment, profitability or broker authorization.

Full strict regression 1,869 passed, 5 skipped, 18 warnings. Port preflight,
compileall, pip check and wheel build passed. Wheel SHA256
`af1978f769e60a37decf31f2c9b82df47481b9203c40526fd25ae81b1e000625`.
Hosted exact-head CI pending. No broker connection, order, authority,
deployment or protected forward-cohort change.

### F74 / F35 recovery — finite margin and leverage research (v0.3.81)

The fitness baseline's unexercised quant_margin_research.py was audited
on exact v0.3.80. No runtime module import or function consumer was
identified. Its calculations are offline common-account-currency
linear exposure diagnostics, not an actual venue margin model or
order authorization. Retain the independent governor and existing
broker/account/sizing interfaces untouched.

On the exact parent, finite maximum-sized inputs produced infinite
free-margin/utilization/margin-level results; maximum numerator
over maximum stop plus maximum costs returned false zero notional
instead of 0.5. Equal and opposite stressed PnL terms each overflowed,
producing NaN stressed equity, NaN surplus and false maintenance breach
rather than the original equity. Compensating covered forward factors
and extreme high/low ratios overflowed although the real answers were
finite. Boolean and malformed inputs could be accepted or raise
nonuniform errors. Seventeen of 56 targeted tests failed before changes.

Extract the exact existing finite real/nonboolean input normalization
from capital_preservation into one shared offline research number
contract (no behavior change to F73). Use exact rational intermediates
for margin, risk notional, linear stress, pip value, covered forward,
EWMA variance and drawdown recovery. Convert only final results;
reject nonfinite/unrepresentable outputs and nonzero values that would
underflow to zero. For Parkinson variance use log1p for near-equal
positive prices and finite log difference if the price ratio overflows,
with normalized summation. Preserve all existing signs, domains, zero
margin-level null, maintenance breach comparison, exposure/risk
constraints, and execution_authorized=False where applicable. Do not
reuse this diagnostic as a broker permission or change governor sizing.
No added dependencies or external data.

56/56 targeted checks passed; 105 across the two research modules
and shared helper. Local coverage: quant_margin_research 72/72 statements
and 20/20 branches, shared helper 20/20 and 6/6, capital preservation
33/33 and 10/10 after extraction, 125/125 and 36/36 total. Coverage
is not real broker, strategy or profitability validation. Actual
deployment, order lifecycle and prospective evaluation remain separate.

143 focused risk regressions passed, then full strict 1,925 passed,
5 skipped, 18 warnings. Port preflight, compileall, pip check and
wheel build passed. Wheel SHA256
`f0fe9a2695563dab42acc2611e608f79cccd86e5fae188a9b14cad69308034de`.
Hosted exact-head CI pending. No broker connection, order, authority,
deployment or protected forward-cohort change.

### F75 / F33 recovery — shared native check request preparation (v0.3.82)

On exact v0.3.81, the ASTs of prepare() in native_mt5_check.py and
native_adaptive_check.py were identical. The adaptive CLI, native
service and forward evidence paths already depend on the adaptive
protocol's distinct generator, names and receipt parser. The older
fixed-limit protocol remains separate, not interchangeable. Extract
only the duplicated preparation body into the existing native probe
utility; keep explicit version, script generator, names and caller
scope. Both variants use the existing server/login/symbol validation,
strict buy/sell selection, redirected-path checks, exclusive creation,
CRLF ASCII request, 128-bit challenge, expiration and existing source
hash contract. Each protocol retains its own verification and risk
logic; no native MQL5 source, order authorization or risk policy change.

Pin the exact parent script SHA256 values:
- legacy: `3e266e91ec7a729bb15a893cdc6bcdd7da1370047ae27a0354739b79efaf3d77`
- adaptive: `eccd7f8683ff85a87dc912eb386e8790660b0df318ac6c851caa76d06402dedf`

44 compatibility fixtures passed on the unmodified parent and after
extraction (deliberate equivalence test, not a behavioral red/green
fix). Both sides, explicit/default time conversion, exact request
bytes, filenames, metadata, file collision refusal, invalid server/
login/symbol/side, challenge names, missing directory and no overwrite
are exercised. Receipt parser rejects wrong protocol and expiration;
the exact consumed marker bytes and no-order flags are preserved.
118 focused regressions including native service, forward evidence,
snapshot, risk and adaptive sizing passed. Native MQL5 byte identity
does not constitute a new MetaEditor compile or actual terminal test;
those remain physical terminal commissioning gates. No broker
connection, orders, deployment or protected prospective cohort change.

Prior F74 exact v0.3.81 hosted research, installer, browser and
quarantined media audit all passed (run IDs 53098075319, 53098075316,
53098075280, 53098075338 respectively).

Full strict suite: 1,969 passed, 5 skipped, 18 warnings. Local port
preflight, compileall, pip check and wheel build passed. Wheel SHA256
`66b22c11156129bf63d453525f830592c7906c39e94c1a982244e72e43ae4264`.
Hosted exact-head CI remains pending.

### F76 / F36 recovery — read-only pairing lifecycle and safe CLI diagnostics (v0.3.83)

On exact v0.3.82, the real CLI/service and adapter with an inert MT5
library and keychain reproduced a failure family: arbitrary SDK
exception text reached the console, discovery failure after successful
initialization left a half-open adapter, and disappearance or changes
in terminal/account identity between initial snapshot and discovery
still reported connected_read_only. A disconnected terminal, changed
login on the same server and changed demo mode could even reach the
hypothetical check callback. Interruptions and cleanup exceptions
could escape as raw tracebacks. These are fixture reproductions, not
observations of the operator's actual terminal.

Require the second observation to confirm terminal, connectivity,
server, login and mode against the initial scoped account before
reporting a successful read-only pairing. Existing local installation
inventory continues to leave account and connection evidence unknown.
A typed locally constructed failure retains canonical numeric IPC
guidance (including -10005) and known scope/bridge diagnostics without
echoing arbitrary external exception text. The adapter and handshake
service release their failed initialization/discovery, while the CLI
releases a returned successful handshake on all paths. Unconfirmed
cleanup returns a nonzero status and explicit guidance, not a success
or blind retry. Keep masked account output, visible-password opt-in,
native keychain behavior, successful return codes and existing
hypothetical check path. No submit path, no MT4 bridge claim, no new
authority, no risk policy changes and no broker or credential access.

33 new inert pairing cases, 24 failing on the exact unmodified parent
and nine passing; all 33 passed after the fix. 103 focused tests passed,
one platform-dependent test skipped. Focused combined statement/branch coverage measured
42% of broker_cli and 82% of broker_connection (combined 61%);
command dispatch and other uncovered CLI families remain open rather
than counting F36 complete. Physical Windows connection and actual
brokers remain separately unqualified.

F75 exact v0.3.82 hosted research, installer, browser and quarantined
media audit all passed (53104905803, 53104905862, 53104905878,
53104905817). This is compatibility evidence, not a new native compile
or an actual MT5 connection.

The first full regression completed with 2,001 passing, five skipped
and one failure in the unchanged provider-key HTTP test, which
expected a provider status after a successful save acknowledgement.
A deterministic inert HTTP reproduction on both the exact unmodified
parent and candidate paused the handler immediately after its
successful POST response write (no sleeps or real provider calls).
The follow-up GET returned 409 Credential operation in progress while
provider_key_lock was still held. The credential operation is already
complete but the lock is released in finally only after emitting the
response. This is a pre-existing acknowledgement race, not a pairing
regression; the provider manager and secret broker source files are
unchanged. Preserve it as separate F76a recovery work, with no bypass
of genuine concurrent-operation checks. A full rerun is required
before publishing F76; the identified race remains open regardless.

Unmodified full strict rerun: 2,002 passed, five skipped, 18 warnings.
Port preflight, compileall, pip check and wheel build passed. Wheel
SHA256 `fbfac6e8acccf01cbe4834d604bdf58346cfdbd6244df4a21d2a0b8db073bf74`.
Hosted exact-head CI pending; F76a remains the next repair priority.

### F77 / F76a recovery — provider credential acknowledgement ordering (v0.3.84)

The intermittent provider-key status test from F76 is now a deterministic
loopback regression. All five completed credential operation types
(status, save, forget, approved discovery, approved completed calendar
import) plus seven failure variants were tested against exact v0.3.83.
The first response is written by the real HTTP handler and held at an
Event barrier before the handler returns. The client already receives
the response, then issues a second GET. The parent returned 409 for all
12 cases because the previous handler still held provider_key_lock.
Five genuine active-operation concurrency cases passed on the parent.
No arbitrary sleep, retries, external provider calls, real API keys or
changes to the existing provider/approval/credential contracts.

Construct each sanitized response status and payload under the existing
nonblocking credential lock, including metadata and operation errors.
Release the lock in finally before invoking the JSON response writer.
The lock still covers the entire real credential operation, including
the discovery and calendar import/store work; no early unlocking of
those operations. Existing response payloads, codes, loopback/origin
checks, explicit provider approvals, read-only scope, no-store and
execution_authorized=False on successes remain unchanged.

All 12 acknowledgement cases now return the expected response followed
by HTTP 200 with correct credential status while the previous response
handler is still paused. Five Event-gated genuine concurrent operations
each reject all five competing provider routes (25 HTTP 409 responses)
without invoking additional operation callbacks. All 17 targeted
cases and 99 focused credential, calendar, broker and pairing tests
passed. No local Windows keychain or real provider commissioning is
claimed; F36 other command families remain open.

F76 exact v0.3.83 hosted research, installer, browser and quarantined
media audit all passed (53111477413, 53111477441, 53111477390,
53111477387). This closes its tested pairing family, not all broker
CLI commands or actual broker execution.

Full strict regression passed on the first run: 2,019 passed, five
skipped, 18 warnings. Port preflight, compileall, pip check and wheel
build passed. Wheel SHA256
`06012d3568e8f9da94b320c1d883dc9001193bf53a957a008d16fe016b7c78e6`.
Hosted exact-head CI remains pending.

### F78 / F36 recovery — native broker CLI diagnostic boundary (v0.3.85)

The exact v0.3.84 CLI was exercised with the real argument parser,
inert dispatch substitutes and synthetic local request/receipt files.
Native probe, adaptive service and market commands echoed arbitrary
ValueError messages, and market commands echoed OS paths and decoder
details. Malformed numeric fields in actual risk, adaptive check and
market receipt fixtures exposed their raw input in diagnostics. Unexpected
runtime/overflow errors, EOF and cancellation escaped the CLI; a returned
nonfinite value was emitted as non-standard JSON. 25 of 60 tests failed
on the exact parent; 35 existing compatible cases passed.

Define a shared NativeDiagnosticError (a ValueError subtype) for existing
locally controlled validation messages only. Migrate explicit safe
validation raises in the six directly used native modules without
changing their predicates, scope, challenge, source, receipt or risk
logic. The only dynamic guidance is the validated nonce for recovering a
pending market receipt. The three CLI families use one failure renderer:
preserve controlled messages and useful file/encoding guidance, do not
echo arbitrary file/SDK/OS exception content, and return non-authorizing
exit 4 for cancellation, malformed or unexpected failures. Reject
nonfinite JSON rather than emitting NaN/Infinity. Preserve parser exit
2 and exit 0 for completed diagnostic responses, including blocked,
partial, not-ready and timeout statuses; these statuses are not evidence
of actual broker readiness or trades. Update the native commissioning
documentation accordingly. No new order authority or broker call.

All 60 new tests passed after the fix, covering all 14 native command
dispatches and exact arguments, six-timeframe sequencing/early stop,
sanitized exceptions, actual corrupt local file rejection without
consumption, valid unattested receipt consumption/replay rejection,
pending challenge guidance, no-ready/no-request status, and input/folder
requirements. No real terminal, credentials, market service or remote
operation. The three generated native source hashes are byte-identical
to the parent:
- market: `ddc7fa7f65e6902afeb81ac86f65ea4ce812ea5f98e0e97827eda93aa6bb9a18`
- adaptive service: `a039a9d8d6b5647c9e5885040233fe0ed94718febe398d353e63067b01d66e30`
- adaptive check: `eccd7f8683ff85a87dc912eb386e8790660b0df318ac6c851caa76d06402dedf`

311 focused tests passed, one platform-dependent test skipped. On the
expanded focused set, broker_cli combined statement/branch coverage
measured 78% (61 of 289 statements uncovered); the previous focused set
was 42% with 157 uncovered. Remaining non-native command routing,
prompt/error paths and real Windows commissioning are still open.

F77 exact v0.3.84 hosted research, installer, browser and quarantined
media audit all passed (53117165570, 53117165579, 53117165649,
53117165544), closing the F76a credential acknowledgement race.

Full strict regression: 2,079 passed, five skipped, 18 warnings on
the first run. Port preflight, compileall, pip check and wheel build
passed. Wheel SHA256
`7fbb9cf8423d8d733bbab1abe7c185a1c2bfa4228d0c624d3b8b020f38997a01`.
Hosted exact-head CI remains pending.

### F79 / F36 recovery — credential-free IPC and authenticated MCP diagnostic CLI (v0.3.86)

On the exact v0.3.85 parent, 25 of 46 new public-dispatch regression
cases failed before changes. Hidden MCP input could fall back to echoed
stdin after a GetPassWarning. Unexpected prompt/backend exceptions
(including cancellation) escaped or exposed arbitrary text; diagnostic
results could emit nonfinite JSON or falsely suggest order authority.
Timeout range enforcement depended on the IPC backend rather than the
CLI argument boundary.

The public CLI now rejects invalid timeout/port before invoking a backend
or prompting, elevates GetPassWarning before echoed input can occur,
preserves deliberately visible local input with --show-password, handles
prompt/backend exceptions without exposing arbitrary text, and validates
a non-authorizing result before emitting strict JSON. Exit code 2 remains
reserved for invalid command-line arguments; exit 0 requires the respective
diagnostic readiness status; other results/errors return 4. Existing
diagnostic status and controlled guidance are preserved. No SDK, native
MQL5, broker protocol or order authority changes.

All 46 new cases passed; 173 focused CLI, MT5 diagnostic, native dispatch,
pairing and credential tests passed. Strict full suite: 2,125 passed,
five skipped, 18 warnings on the first run. Port preflight, compileall,
pip check and wheel build passed. Wheel SHA256:
`a8652e70cf0b7c250d6ca9792a709b46e4bb6afef9985b49346203fd0305e2de`.
All new tests used inert inputs and mocked backends; no real MT5 terminal,
API key, broker login, trading or order dispatch. Existing local HTTP
fixture tests remain unchanged. Actual Windows commissioning, other
discover/provider/pairing CLI prompts and profitability remain open.

F78 exact v0.3.85 hosted all four workflows passed
(53123761963, 53123761919, 53123761983, 53123761978). F79 awaits exact
hosted CI.

### F80 / F79a recovery — broker status reads under database contention (v0.3.87)

The exact v0.3.86 Windows installer workflow (run 53129751848,
job 164523341986) failed `test_failed_poll_is_not_current_but_retains_last_snapshot`
on its first healthy HTTP read (two-second client timeout; server later
aborted its response). It reported 2,125 passed, one failed and four
skipped. Other three exact workflows succeeded. The ordinary failing test
passed locally, so the exact Windows timing root cause is not proven.
The failed job was rerun once without changing its tests or workflow.
Exact v0.3.86 rerun job 164542686855 passed (2,126 passed, four
skipped, 11 warnings; zero known default dependency vulnerabilities).
All four required v0.3.86 workflows are now green. The independently
reproduced contention defect is fixed below, not claimed as a proven
explanation of the original Windows timing incident.

Inspection revealed a related, independently reproducible blocking
defect: the three demo receipt status readers started BEGIN IMMEDIATE
transactions, unnecessarily acquiring SQLite's writer reservation even
when the broker lock was busy. With a real WAL writer holding an
uncommitted invalidation, the production HTTP handler timed out under
the existing one-second busy-read budget on the exact parent.
The new query-only transaction contract was also absent on the parent
(two failed, 33 passed on the paired test files).

Use a deferred, query-only read transaction for inventory, account-risk
and order-check status. These reads retain a consistent committed
SQLite snapshot for every projection. Existing write transactions
continue to use BEGIN IMMEDIATE, with unchanged receipt validation and
risk predicates. The HTTP test proves the busy response displays only
committed evidence, invalidates freshness and never authorizes orders;
the committed invalidation becomes visible on the next read. The direct
test proves a concurrent WAL writer can commit without changing an
already-established reader snapshot, and query-only rejects writes.

Both new tests passed; 35 paired-file tests passed. Earlier expanded
focused set (before adding the direct transaction test): 113 passed.
Strict full regression: 2,127 passed, five skipped, 18 warnings. Port
preflight, compileall, pip check and wheel build passed. Wheel SHA256:
`5ef0e2829dd0afec0495defb5b23bcbc43436f2a9382800b69120625f02f5e57`.
No timeout budget, test coverage or workflow gate weakened. No real
terminal, order, governor or credential operations. Actual Windows
commissioning and profitable forward results remain distinct gates.

### F81 / F36 recovery — local broker pairing prompt boundary (v0.3.88)

50 of 67 new public parser/interactive command regression cases failed
on exact v0.3.87 before changes; 17 compatibility cases already passed.
The shared connect/check prompts did not catch EOF, cancellation or
uncontrolled local setup exceptions, and getpass could fall back to
echoed input. Configuration construction followed credential storage;
keychain construction and interruption could escape the CLI boundary.

Reuse the existing MCP hidden-input safeguard through a shared local
secret reader, preserving deliberate --show-password and exact password
whitespace. Validate the non-secret configuration before reading or
saving the password. Invalid/empty input still returns 2; unavailable,
cancelled or unexpected prompt/setup failures return a controlled 4
without creating a keychain, adapter or diagnostic state folder.
Unavailable or interrupted keychain storage returns 3 without constructing
an adapter; it does not claim that an interrupted write was rolled back.
Read-only pairing, binding, verification, disconnect and hypothetical
check behavior remain unchanged.

All 67 new tests passed. Cases cover each early prompt, both CLI
commands, both password modes, hidden warning before echoed fallback,
empty and invalid selections, local setup errors, keychain construction
and cancellation, exact config/password forwarding and disconnect.
246 focused tests passed. Strict full regression: 2,194 passed, five
skipped, 18 warnings on the first run. Port preflight, compileall,
pip check and wheel build passed. Wheel SHA256:
`62498f727dbac2ff20b44ca67dc2cf11ad1758476e94f59f4aeea6e69f1366c7`.
Only inert credentials, mock terminal/OS keychain and local fixtures;
no actual broker, account, password, order authority, strategy or risk
policy changes. Remaining discover/provider CLI branches and actual
Windows commissioning are open.

F80 exact v0.3.87 all four hosted workflows passed
(53136800062, 53136800145, 53136800106, 53136800024); original Windows
timing cause remains unproven, but the reproduced WAL contention defect
is hosted verified. F81 exact hosted CI remains pending.

### F83 / issue #28 exact Python historical reproduction (v0.3.89)

The frozen historical fixture and actual scanner blob are present on
the current branch and unmodified. Scanner Git blob
`a56cf247cd4d64d2868d8df69626a620ff98396c`; fixture blob
`f6a2bb1c9396e26dd7a9caf69ed801cd4dd51875`; fixture canonical LF SHA256
`73a676342a61bcbd831a3a7b0c6c6170cbdd99cb284a9458c6b566db9a9d506d`.
All 500 completed BTCUSDT M15 fixture rows (20–25 December 2026)
pass canonical row parsing, continuity and prefix invariance at **every**
one of 500 prefixes. Actual Python scanner output: 313 candidates
across 234 bars, 34 conflicting candidate bars. Candidate manifest SHA256
`220efa33d507519fdd677385e6784ca837418ec5f9cda12bbbf50cd312a21a32`.

Added repository diagnostic `python -m scripts.issue28_historical_reproduction`.
It checks pinned source and fixture bytes (canonical LF), records supporting
source and candidate hashes, and reuses the existing scanner and evaluator.
The originally stated mirror convention selects highest evidence even
if there is opposing evidence, with a deterministic tie-break. Its
candidate index windows [20,296) and [300,496) allow four subsequent
completed bars within [20,300) and [300,500). This reproduces all
published rounded aggregates; it does not establish exact per-event JS
mirror parity, as the original mirror source/results were not archived.
The existing replay rule (skip opposing candidates) is unchanged.
Controls are predeclared diagnostics, not optimization:

| Convention | Development n / return | Heldout n / return |
|---|---:|---:|
| Historical mirror, next-open, 6 bps | 46 / +8.0501% | 30 / -2.0568% |
| Existing conflict abstention, next-open, 6 bps | 45 / +1.5043% | 28 / -2.7862% |
| Historical selection, second-next-open, 6 bps | 39 / -3.2126% | 28 / -0.7729% |

The next-open historical entry is optimistic because the assumed
candle availability is close + 1001 ms. The second-next-open control
does not assume execution before that time. All three heldout controls
are net negative, including mirror 0 bps (-0.2779%) and 12 bps
(-3.8040%); none qualifies for promotion. Unit-notional log-return
proxies only; no broker quotes, funding, stops, sizing or fill claims.

The exact parent has no diagnostic module (new test collection failed);
actual scanner itself was not defective or changed. Seven new tests
passed; 50 focused; strict full 2,201 passed, five skipped, 18 warnings.
Port preflight, compileall, pip check and wheel build passed. Wheel SHA256
`d42cbc4596f85053d43203c45e64100fdee5f4a8312625d63ad967cc9fe1a844`.
Diagnostic lives in the repository, not an installed execution command.
The historical fixture and baseline scanner remain unchanged.
No prospective inputs accessed, no issues/comments altered, no new
observations or order authority. The next bounded milestone remains a
separate immutable prospective runner with actual issuance prior to
entry, explicit clock/data digests, deduplication/restart and four-bar
settlement. Do not backdate or supersede the five old unverified JS
observations or the protected daily benchmark. Hosted CI pending.

### F84 / issue #28 immutable Python observation and issuance core (v0.3.90)

Added a dedicated, non-authorizing local SQLite ledger for a distinct
BTCUSDT USD-M M15 Python cohort, `issue28-python-btcusdt-m15-v1`.
The fixture cohort and database are separate and fixture clocks cannot
be supplied to the public real-clock issuance entrypoint. No existing
issue comments, protected benchmark, or historical receipt state were
opened or changed. No network fetcher, CLI scheduling, settlement or
broker execution route has been enabled.

The core expects a caller-supplied public response envelope with exact
instrument/venue/timeframe, 100 original rows and integer receipt UTC
milliseconds. Receipt provenance is explicitly caller-asserted,
unattested; production obtains observation/commit clocks locally.
The parser validates raw ordering, grid, future bars, row width,
finite positive prices, bounded scalars, closure and the latest
eligible bar under the original close+1001ms assumed availability.
It rejects stale transport (15 seconds), mismatched overlapping
closed observations, and clock regressions. All canonical closed rows,
full raw-row and envelope hashes, exact scanner source hash, default
config, parser/contracts and issuance source hashes, and all latest
candidates are retained. Highest evidence selection with deterministic
ties is a named cohort convention, not a change to the scanner or
existing conflict-abstention/risk runtime. A source-version change
cannot silently enter the same cohort.

There is one unique receipt per completed candle. SQLite immediate
write transactions, FULL synchronous durability, unique candle keys,
append-only triggers and row-digest checking enforce local persistence.
Read views are query-only deferred. The actual proposed entry is the
first 15m open strictly after the observed clock; the plan, candidate
and four-bar exit boundary must be durably committed before that
entry. Only a post-commit clock sample before the boundary can produce
a confirmed issuance receipt. Crossing the boundary or regressing the
clock is recorded as missed; a crash before confirmation leaves the
original receipt unconfirmed. The current core refuses additional
candidate issuance while a confirmed/unconfirmed plan is unresolved;
it does not silently retry, backdate or release a pending plan.
No-signal/blocked observations remain distinct. This is local evidence,
not externally notarized and not actual positions/fills.

Parent lacks the issuance core (new tests fail to collect). All 33 new
fixture and negative tests passed, including actual Python scanner
selection on inert data, ineligible/stale/oversized inputs, boundary and
clock crossing, duplicates/concurrency, source drift, restart, crash
after prepare, append-only and digest checks, and isolation. 73 focused
tests passed; final strict full regression 2,234 passed, five skipped,
18 warnings. An earlier full run had 2,232 passes; final exact suite
includes additional huge-integer rejection and source-version binding
tests. Port preflight, compileall, pip check and wheel build passed.
Wheel SHA256 `b6f78d909f3be508bb733a92f41cbbd77b79a762a4f20f6e283c9acef38b9ab8`.
No prospective observation, actual provider call, account or order;
no risk or scanner changes. F83 historical reproduction passed all
four hosted workflows (53156603682, 53156603675, 53156603631,
53156603636). F84 hosted pending.

Next: separate append-only four-bar resolution of confirmed issuance
with fresh public candle capture, strict maturity/continuity, preserved
entry and cost 0/6/12 bps. Mark missed/unconfirmed without scoring or
retroactively authorizing, then end-to-end fixture, connector and fresh
cohort commissioning. Do not schedule any real issuance until complete
and independently verified. Original five mirror results and existing
separate daily prospective benchmark remain untouched.

### F85 / immutable four-bar Python prospective settlement (v0.3.91)

Connected a separate, non-authorizing outcome stage to the issue #28
Python ledger. No new cohort has been started and no existing mirror
or protected daily benchmark has been read or modified. Production
requires the actual local UTC clock and a fresh caller-supplied,
same-scope public 100-row envelope; synthetic fixtures retain their
isolated test clock and database. Provider identity and receipt time
remain caller assertions, not exchange attestation; there is no
actual provider capture or scheduling in this change.

A confirmed candidate can score only after its exact scheduled fourth
bar is closed and available under the close+1001ms policy. The
four contiguous bars use the first opening print and fourth closing
print, signed log-return basis points at fixed 0/6/12 bps, not account
P&L, realized fill or actual trading authorization. The outcome retains
all closed rows and their hashes, exact four scored rows, input
digest, observation/confirmation IDs, evidence clocks, source version
and the original immutable candidate timing. Settlement performs no
scanner selection on the outcome data. Stale, conflicting, invalid,
unordered or prematurely received data cannot score; when a fresh
contiguous window has lost the fixed entry, record an explicit
missed_outcome_window with no score. A crash leaving the original plan
unconfirmed can only resolve missed_unconfirmed at/after the fixed
entry, never synthesize confirmation or score. Late original
confirmation cannot overwrite that resolution. Existing missed
commit-deadline/regressed-clock plans never score.

The dedicated database migrates once from the initial issuance schema
by appending an outcomes table and immutable triggers, preserving
stored body bytes, with a durable schema marker to reject a deleted
outcome table instead of silently re-creating it. Exact source version
matching prevents settlement of incompatible earlier records. Unique
observation-linked outcomes are inserted under the same immediate
transaction as the pending-state check. Scoring is independently
reconstructed from stored rows when reading outcomes, and a forged
score with recomputed digest still fails semantic verification. Only
verified terminal resolution permits a new candidate; no duplicate
outcomes on retry, restart or parallel settlement. Overlapping closed
rows are checked against both archived observations and outcomes.
This is local integrity, not externally notarized evidence.

All 26 new settlement tests failed on the exact F84 parent (missing
settlement capability), then passed. The cases cover both directions,
exact first-open/fourth-close/costs, embargo, missing windows, stale
and revised data, post-issuance overlap, unconfirmed and delayed
acknowledgement, missed-commit rejection, source drift, transactional
concurrency, restart, tamper checking, migration and missing-table
rejection. 59 issuance+settlement tests and 99 focused tests passed;
strict full regression 2,260 passed, five skipped, 18 warnings on
the first run. Port preflight, compileall, pip check and wheel build
passed. Wheel SHA256 `49b7d44b778604478f886096683a5b8e697dd1f1234dd778c7b5d6ef3872274a`.

F84 exact v0.3.90 hosted all four workflows passed
(53163892772, 53163892673, 53163892713, 53163892706).
F85 exact hosted all four passed after one unchanged Windows retry
(53171075159, 53171075115, 53171075053, 53171075084; retry job
164671740066, 2,261 passed/four skipped). First media-workflow
connection-abort failure is retained in F86a. No actual candle retrieval, prospective
receipt, account, risk-policy, scanner, order or broker change.
Next: integrate and test credential-free fresh public candle
capture and an explicit read-only cycle/report entrypoint for a new
cohort, independently verify source freshness and actual infrastructure,
then commission only after hosted verification. Do not duplicate the
existing paper-forward chat or the protected daily benchmark.

### F86a — v0.3.92: bounded denied-request transport cleanup

The v0.3.91 quarantined-media Windows workflow 53171075084, job
164653112352, reported one failure in
`test_account_scope_preview_route_restricts_origin_and_payload`:
WinError 10053 while receiving the wrong-Origin denial; 2,260 passed,
four skipped. The dependency audit reported no known vulnerabilities.
The other three hosted workflows succeeded. An unchanged retry of
the failed job (164671740066) passed 2,261 tests, four skipped,
and the exact v0.3.91 head is fully green. The exact Windows
connection-abort cause has not been established.

Independent inspection and deterministic tests show that early POST
denials could close a connection without consuming a pending small
body. The correction preserves every Host/Origin check and response
code; it explicitly closes the connection and discards bytes only for
one unambiguous decimal Content-Length of at most 16,384 bytes and no
Transfer-Encoding. The deadline is an absolute 250 ms, and rejected
bytes are never parsed, logged, authenticated or dispatched. Malformed,
ambiguous, oversized and interrupted bodies remain denied. No change to
valid MT4 pairing/heartbeat, MT5 risk or order permissions.

Exact-parent comparison: 16 failures and one pass; candidate: all 17
pass, including framing, time budget, interruption, binary bytes,
no state calls and a real incomplete-body socket. Focused broker suite:
83 passed; strict full regression 2,277 passed, five skipped, 18
warnings, independently repeated after the version update. Port preflight, compileall, pip check and wheel passed.
Wheel SHA256 `6f78e53097537089e3fcf2624cdf17536577ea9fc43a2880a75641c805407163`.
No actual prospective observation, broker operations or risk-policy
changes. Actual provider capture and separate cohort CLI remain next
after verification. Protected existing observation cohorts unchanged.

### F86 — v0.3.93: external public candle capture to isolated paper-testing CLI

F86a v0.3.92 exact hosted research, quarantined-media, installer and
historically named APEX Windows workflows all passed (53177659556,
53177659494, 53177659490, 53177659580).

The new `ict-smc-issue28` entrypoint accepts only a bounded regular
JSON file containing the exact BTCUSDT USD-M 15m public response,
100 raw rows and the actual caller receipt timestamp. The external
read-only Binance connector remains the caller; no credential, private
endpoint or order interface is introduced. The envelope has exactly
`symbol`, `venue`, `interval`, `received_ms`, and `rows`. Capture
the actual UTC millisecond receipt time immediately on response, not
the requested candle time. No clock override or fixture mode is
exposed through the CLI. The 15-second transport age and exact latest
completed candle rules remain unchanged.

Commands (the state directory is an existing dedicated directory;
do not point it at any protected earlier ledger):

- `ict-smc-issue28 validate-input --input receipt.json`: validation
  only, no scanner, database or observation.
- `ict-smc-issue28 cycle --input receipt.json --state-dir <dedicated-dir>`:
  only after separate commissioning. Validate first, settle prior
  confirmed candidate first, then observe with actual local clock.
  Duplicate, abstention, missed and pending statuses remain explicit.
  If settlement fails, do not observe. If observation fails after
  settlement, return the known settlement result and indicate review
  of the ledger; do not pretend earlier receipt was rolled back.
- `ict-smc-issue28 report --state-dir <dedicated-dir>`: opens the
  existing scoped SQLite database read-only (mode=ro), refuses
  missing/corrupt/old schema, verifies receipts without migration,
  reports per-status counts and confirmed scored mean net log bps
  and positive-rate fractions at 0/6/12bps. Undefined metrics (no
  score) are null. Cumulative duplicate count is null because
  duplicates never write records. No account PnL or realized fills.

Exact real public receipt: 2027-01-01 19:07:35.702 UTC, CLI validated
19:07:36.108 UTC; 100 raw, 99 eligible closed; final eligible open
2027-01-01 18:45 UTC. Receipt SHA256
`9da69f96a48d34c3d51ee17a18bc8932b3d71bc0141bbb96cf9f9c4b57a0c4e2`
and parsed content SHA256
`eccd9177e5b0978ce6dda3878049d7d9da6e21f742bf5fe3853b81d7434198af`.
Local caller receipt and provider identity remain unattested. The
same input was subsequently rejected as stale. The dry-run never
executed the scanner, created a prospective database, issued or
scored a candidate; never reuse this already-viewed receipt for a
prospective cycle. No private data, actual broker operation, or
change to the scanner, governor or protective controls.

The ledger source hash necessarily changes for read-only opening
support before commissioning; no existing real cohort was created
in F84–F86. Fixture records are confined to disposable tests. Prior
mirror and separate protected daily benchmark remain unchanged.
32 new exact-parent failures (missing capability), all 32 pass;
98 focused including frozen reproduction and isolated ledger fixtures.
Strict full suite: 2,309 passed, five skipped, 18 warnings. Port
preflight, compileall, pip check, installed command help and wheel
build passed. Wheel SHA256
`a99081c4a3e3aced56279898f9442ec9a729ddab969758db6edc3cc22fe0c1a5`.
F86 awaits exact hosted CI; only after that gate may a distinct
fresh BTC M15 commissioning receipt be obtained and recorded.

### F88 — v0.3.94: provider discovery CLI credential boundary

F86 v0.3.93 exact hosted all four passed (53185806734, 53185806733,
53185806719, 53185806713). F87 separately commissioned the immutable
BTCUSDT M15 cohort on that exact version with an initial no-signal
receipt on 2027-01-01 20:02:51.645 UTC. Four-week sampling is separate
and uses 30-minute checks rather than every M15 candle. Engineering
never reads or tunes against the frozen cohort's forward outcomes.

F36's remaining provider discovery CLI had reproducible unguarded
factory/key-status/TTY and storage exceptions. Invalid or duplicate
provider metadata could proceed, a key save could be unconfirmed, and
a malformed/authorizing discovery result could be reported ready.
The new boundary checks unique provider, market-data scope and strict
non-authorizing status; reuses hidden input (never visible fall-back),
confirms storage and rechecks—not resolves—the credential state after
explicit approval. The exact HTTPS destination and 15-second discovery
timeout remain unchanged. Only the exact known server with a strict
non-authorizing flag and valid unique tool metadata yields a count.
Local/SDK/remote exceptions and interrupts produce sanitized messages;
a partial native keychain write is not claimed impossible. No tool
invocation, key submission, actual provider connection, broker order,
risk control or protected scanner change.

Exact parent: 37 failures, 19 passes; candidate: 56 passes, with
234 focused provider, HTTP key acknowledgement, pairing and IPC/MCP
diagnostic cases. The terminal inventory discover CLI remains a
separate open boundary. Actual native keychain and provider handshake
commissioning are not proven by fixtures.
Strict full suite: 2,365 passed, five skipped, 18 warnings. Port
preflight, compileall, pip check and wheel build passed. Wheel SHA256
`f23fd658af8c16f40f3cfdfcf8dbece82dc055db2aa196fea58b50b138319613`.
F88 awaits exact hosted CI on the draft.

### F89 — v0.3.95: terminal discover CLI receipt and failure boundary

F88 v0.3.94 exact hosted all four passed: research 53199839686,
historical APEX integration 53199839698, Windows installer 53199839716,
quarantined media audit 53199839708.

Reproduced unhandled OS/runtime exceptions and interruption in the public
`discover` dispatch, together with malformed, nonfinite, contradictory
or falsely authorizing local inventory and native hint receipts. Validate
the existing bounded terminal projection before requesting the native
hint; require UTC observation, exact non-authorizing fields, unique PID
and installed-path identities, consistent running/installed state,
matching local executable names/paths and unverified account identity.
Multiple legitimate running instances on one executable remain recognized.
The optional native MT5 server hint retains its local/unattested status,
with no verified broker identity. A malformed receipt or unexpected error
returns a sanitized empty JSON unavailable response and exit 4, without
mutating the original inventory. Expected observed, partial, unavailable
and unsupported-host outcomes retain their previous wire and exit
semantics. Unsupported hosts cannot claim a native heartbeat.

Exact parent: 66 failed, 9 passed. Candidate: 75 new cases pass;
360 focused cases passed, one Windows-only skipped. Actual Linux CLI
reports unsupported_host and no execution authority. No terminal launch,
account/keychain access, broker connection, order submission or risk
control change. No change to HTTP inventory, provider interfaces, or
frozen forward scanner. Actual Windows inventory and native heartbeat
evidence on the operator's machine remain pending. F36's post-storage
adapter and handshake service construction boundary remains a candidate
for independent reproduction, not a verified fix.

Strict full suite: 2,440 passed, five skipped, 18 warnings. Port
preflight, compileall, pip check and wheel build passed. Wheel SHA256
`9acbb809d7441e708d60898166eed4ad2c1ee4a5266559e3b00114109dc72e1d`.
F89 awaits exact hosted CI on the draft.

### F90 — v0.3.96: post-storage broker CLI adapter setup isolation

F89 v0.3.95 exact hosted all four passed: research 53206908745,
historical APEX integration 53206908650, quarantined media 53206908713,
Windows installer 53206908665.

The post-keychain CLI constructed both MT4 and MT5 adapters and the
handshake service outside its controlled exception boundary. Reproduced
selected-adapter and service constructor failures/interruption plus
unselected-platform failure blocking a valid selected-platform flow.
Only build the operator's selected inert read-only adapter; guard
construction of that adapter and its handshake service before attempting
the handshake. Unexpected setup exceptions/interruption fail with exit 4
and a fixed message; the successful preceding keychain write is not
claimed undone. Do not initiate a connection, diagnostic check or
disconnect after a constructor failure. Preserve the existing verified
handshake identity checks, actual connection ownership and cleanup
boundary, masked account display and check return status.

Exact parent: all 30 new public connect/check tests failed; candidate:
all 30 passed (24 selected-adapter/service failure cases and six
unselected-adapter isolation cases). 378 focused passed, one Windows-only
skipped. Strict full suite: 2,470 passed, five skipped, 18 warnings.
Port preflight, compileall, pip check and wheel build passed; wheel SHA256
`549a682ccfd31256b6ea0e87c62b26c814d8fe8e7cdd0b31d99f481fb00879fd`.
No actual keychain, terminal, provider or broker connection, no trade or
risk control change. Local CLI fixtures verify the named F36 families;
actual physical platform/broker commissioning and F90 hosted CI remain
separate gates.

### F91 / F23: Sharpe diagnostic numeric and moment validity (v0.3.97)

The published per-period PSR / DSR and minimum track record approximation
remain unchanged. Reference: [Bailey and López de Prado (2014), DSR,
eq. 1–2](https://www.davidhbailey.com/dhbpapers/deflated-sharpe.pdf);
[Bailey and López de Prado (2012), Sharpe Ratio Efficient
Frontier](https://davidhbailey.com/dhbpapers/sharpe-frontier.pdf).
On v0.3.96, 50 of 74 new cases failed: malformed/Boolean/unrepresentable
inputs escaped or were accepted, incompatible central moments could
produce scores, overflowed intermediate values and near-degenerate
variance caused invalid results, and a representable negative Gaussian
tail rounded to zero. Reject invalid inputs and materially incompatible
non-excess kurtosis/skewness (Pearson inequality with 16 machine-epsilon
relative rounding tolerance), preserve nonpositive-variance rejection,
evaluate the polynomial and squared standardized distance with exact
rational arithmetic on the finite binary64 inputs, use erfc for the
Gaussian tail, and reject unrepresentable diagnostic hurdles and lengths
as controlled ValueErrors. No new dependencies, no change to thresholds,
trial count assumptions, trading risk or authority. Candidate: all 74
new cases pass; 123 focused validation, selection, trial-family, PDCA and
covariance cases pass. This is a numerical diagnostic repair, not stage
2 qualification, actual returns, model promotion or prospective testing.
Strict full suite: 2,544 passed, five skipped, 18 warnings. Port
preflight, compileall, pip check and wheel build passed. Wheel SHA256
`b3a096aa7e3dd1f5f730c9c001db6246e6b66c69880674bc467d509f27f5e65d`.
Exact v0.3.96 F90 hosted workflows all succeeded (research 53213769220,
historical APEX 53213769244, installer 53213769172, media 53213769284);
F91 hosted CI is pending. No actual broker/credential or protected
prospective cohort accessed by this change.

### F92 / F23: aligned return scale and central-moment stability (v0.3.98)

Exact v0.3.97 reproduced 16 failures in 35 new cases. Subnormal but
nonconstant daily proxy returns could produce a zero population
deviation, wrong Sharpe or trial ranking, incompatible central moments,
or crash the full content-addressed trial-family review. At ordinary
scale, a near-constant series whose mean rounded to one endpoint had
incorrect standardized moments. Normalize periodic observations by an
exact power of two before computing per-period sample Sharpe; calculate
central population moments from normalized offsets relative to an
observed anchor. Preserve true constants and undefined partitions,
fixed trial denominators and the existing PSR/DSR formulas. A varying
path with subnormal or zero rounded dispersion is not a constant;
the unit-bearing covariance stress receipt explicitly reports
unqualified numeric status instead of rounding it to zero risk.
No scaling of saved input observations or cost metrics, no new
dependencies, risk changes, thresholds, retraining or promotion.
All 35 new cases pass; 158 focused selection, F91, covariance, and
trial-family/PDCA tests pass. Includes scale-equivalence at powers
2^-1074 through 2^-20, one-ULP near-constant positive and negative
offsets, CSCV rank agreement, genuine constants and complete family
receipt serialization.
Strict full suite: 2,579 passed, five skipped, 18 warnings. Port
preflight, compileall, pip check and wheel build passed. Wheel SHA256
`5dee44624042c3befed6f3157436f5d78300bd19a47549a2131464be9124d73b`.
Exact v0.3.97 F91 hosted workflows all succeeded (media 53220622153,
installer 53220622244, historical APEX 53220622208, research 53220622200);
F92 exact hosted CI pending. No actual market data or separate prospective
cohort used, no broker/deployment or profitability qualification.

### F92 hosted repair and F93 — complete fixed-CPCV failure receipts (v0.3.99)

The original v0.3.98 tree `4dad5456c5a155dc663b1f8fe4993c0f8d691c7e`
passed research, installer and quarantined-media workflows (53227171736,
53227171749, 53227171725); Windows integration 53227171757 / job
164831429935 failed the actual narrow-viewport framebuffer assertion.
Three intervening branch commits changed only the orb component, budget helper
and frontend contract test; preserve them. On exact repaired head
`99dbb5ce98c94bdd04c504689b8e7286692b7ae1` all four hosted workflows passed
(53229113832, 53229113887, 53229113902, 53229113852). Windows integration
job 164837697116 measured 840px at 1920/DPR2, 787px at 640/DPR2 and 530px
on return to 1440/DPR1, with 19 cockpits and constrained flock recovery
passing. The original failure is retained, not retrospectively called green.
The repaired head includes unchanged F92 Python code; physical GPU/PC
qualification remains open.

F93 uses that repaired head as its exact parent. If a fixed-model CPCV
split fails during fit, weight fingerprinting or metrics, the former
validator raised and lost the entire receipt. It now records the failure
stage without exception text or fictional scores and continues remaining
independent splits. A typed fit-resource deferral or MemoryError instead
stops further fits and marks remaining planned splits unattempted.
Nonconvergence is distinct. All 15 split identities, train/test hashes,
purge/embargo windows, lexicographic assignments and all five path records
remain; incomplete paths have null scores, and the complete-path
distribution is null whenever a path is missing. Explicit interrupts and
system exits still propagate. No changes to the preregistered parameters,
lockbox, path mapping, forecast promotion or order authority.

Exact-parent synthetic tests: 16 failed and two existing abort cases
passed; candidate 18 new tests and 32 focused tests passed. Strict full
regression, compile, port preflight, dependency check and packaging
evidence recorded below. No historical or prospective market samples
were used or retuned.

Strict full regression: 2,597 passed, 5 skipped, 18 warnings (74.54 s);
port preflight, compileall, pip check and wheel packaging passed. Wheel
SHA256 `185ade07cad7c768a418e2102353ef02e2bd18fbeed0a7fa9781a524c4c4babe`.
Exact v0.3.99 hosted CI pending. Nested trial search and calibration
failure receipts, and full staged optimization qualification remain open.

### F94 — nested model selection and evaluation failure receipts (v0.3.100)

Exact parent v0.3.99 `214a480e8dec698921b16ee46ef1b056673d3bb5`
passed all four hosted checks (research 53233515297, historical APEX
53233515329, media 53233515184, installer 53233515336). F93 is verified.

Nested inner nonconvergence formerly still called the prediction/metric
path; fit/metric errors discarded the report, and the chooser could
accept two folds although the declared protocol requires three. Each
inner cell now retains predeclared training/validation hashes and
chronological boundaries before fitting, distinguishes nonconvergence
from fit/metric failure, and has null matched scores when unscored.
Only a complete three-fold converged trial can be selected. An ordinary
failed trial does not prevent evaluating other independent trials; a
typed resource guard or MemoryError stops all remaining model evaluations
across families and outer windows while retaining unattempted cells.
Outer fit, fingerprint, metrics and reliability failures retain their
status without inserting partial scores, calibration diagnostics or OOF
records. Explicit user/process aborts propagate. The existing matched
outer aggregate remains descriptive when only some outer folds scored;
the predictive diagnostic still requires all outer folds. No changes to
purge, embargo, lockbox, model grid, selection objective, risk or order
authority. No historical or prospective market samples were accessed.

Exact parent: 18 failed and 2 abort tests passed; candidate: 20 new and
52 focused tests passed. The synthetic fixtures cover real resource-guard
deferral across families, null scores, complete lineage, ordinary
independent failure, atomic outer reliability and interrupt propagation.

Strict full regression: 2,617 passed, 5 skipped, 18 warnings (77.35 s).
Port preflight, compileall, pip check and wheel build passed. Wheel SHA256
`56cbbdc75ceeb91e34c7cbf9d4b290b84d1d21ef5dc2f56b461787b5e553cdfb`.
Exact v0.3.100 hosted CI pending. Separate calibration failure receipt
coverage and stage qualification remain open.

### F94 hosted repair and F95 — fixed calibration failure receipts (v0.3.101)

Original v0.3.100 `a8c2ca4a24e48600a6deb633612480634ca4b94c` passed
research 53239275532, media 53239275533 and installer 53239275489;
browser 53239275492 / 164870464358 again failed the narrow layout
framebuffer assertion (840px at both large and narrow DPR2). Six later
branch commits changed only the orb component, helper and contract
test. Preserve these changes: exact repaired descendant
`dd4667399c4b2d8f4a602aa39e118cee517a7d06` passed all four hosted checks
(53243552942, 53243552949, 53243552954, 53243552957). Browser job
164884169222 measured 840px at 1920/DPR2, 787px at 640/DPR2, and restored
530px at 1440/DPR1, with constrained flock return in 2240ms. F94 Python
is unchanged and verified on the repaired head; the original failure is
retained. Physical hardware qualification remains open.

F95 fixes the separate fixed-model probability calibration lifecycle.
Each previously validated fold/family receipt is retained before fit.
Unexpected fit, fingerprint, calibration prediction, calibrator fit,
outer prediction, transform, score or reliability failures record a
sanitized stage; no partial scores or prediction records are published.
A typed fit-resource deferral or MemoryError stops remaining model
evaluations, preserving unattempted slots and planned denominators.
RuntimeError text alone cannot impersonate the resource guard. Existing
raw-only results from valid calibration abstention and independent
frozen-weight mutation checks are preserved. Outer metrics and OOF
predictions are assembled before publication, and the independent abort
exceptions continue propagating. No changes to chronology, controls,
fixed parameters, thresholds, lockbox or order authority.

Exact repaired-parent tests: 20 failed, two abort cases passed; candidate
22 new and 83 focused tests passed (including updated former string-based
resource-guard fixture using the actual typed guard). No historical or
prospective market data accessed.

Strict full regression: 2,639 passed, 5 skipped, 18 warnings (77.92 s).
Port preflight, compileall, pip check and wheel build passed; wheel
SHA256 `c398a27ca6708381621ba780e94b4cadca33d7fa04393dca748e917f26a2bf43`.
Exact v0.3.101 hosted CI pending. Final efficacy and staged qualification
remain open.

F95 exact unchanged v0.3.101 head
`6e18100fa9837571777e9e8709c84a2fbd9ce77b` completed all four hosted
checks (53245863926, 53245863929, 53245863953, 53245863946).

F96 fixes numerical underestimation of closed-trade compounded proxy
drawdown: absolute float log wealth and peak subtraction can erase a
real loss after a large prior gain, including a representable subnormal
loss, or erase the residual after recovery. Convert validated binary64
log returns once to a common exact dyadic grid and track integer
peak-relative underwater gaps; convert only each final gap for expm1.
The same kernel is used for observed and resampled max drawdowns.
Retain original simple/log units, starting wealth, nearest-rank
quantiles, fractional tail weighting, nonwrapping blocks, seeds and
path counts. Unrepresentable real inputs now raise controlled
ValueError. No governor, sizing, order authority or actual equity
evidence is changed.

The independent oracle sums exact rational binary64 logs and tracks
the absolute peak. Exact parent: 18 failed, eight passed; candidate:
26 new and 82 focused regressions pass. Full strict regression:
2,665 passed, 5 skipped, 18 warnings (76.74s). Synthetic full-envelope
stress of 5,000 trades, 10,000 paths per method (20,000 total) ran in
12.769s; no market data, broker orders, or sealed cohort accessed.
Compileall, dependency and port preflight and wheel build passed; wheel
SHA256 `1a90d251f8cc6bdbc354253fa6b78e761115a08dbb52a6e919e15ed6e6af185e`.
Exact v0.3.102 hosted CI pending. Stage 3 account/regime risk
qualification and stage 4 actual friction evidence remain open.

F96 original v0.3.102 `b54733d7829c0bf7c994811e1bff68f62983221f`
passed three checks; browser 53251627975 / job 164909998605 again
failed same-DPR narrow-layout allocation (840px at both viewport
widths). One subsequent branch commit changed only the orb's
outer-width fallback condition to a bounded <=700px. Preserve it.
Exact repaired descendant `dd2c8b1062cc6708b154472c0ea4e18f61024b58`
passed all four checks (53253551728, 53253551770, 53253551856,
53253551807); browser job 164918374126 observed 840px at 1920/DPR2,
787px at 640/DPR2, 530px on restore and constrained flock return
2169ms. F96 Python unchanged, hosted verified on repaired descendant;
original failure retained, physical hardware and repeatability open.

F97 validates the existing full-fill simulation event history before
publishing execution performance. Exact replay duplicates are
idempotent, even after settlement. Conflicting events, unknown states,
missing predecessors, invalid per-order chronology or terminal
transitions, malformed payloads, and nonfinite derived metrics make
the whole report unavailable (null counts/metrics, sanitized reason).
An actually empty valid history is distinct from corrupt evidence.
Valid profit-factor null states are explicit. Actual broker latency,
slippage, fills and excursions remain unavailable; no risk governor,
order lifecycle or actual broker authority changes. No partial fills
are inferred by this full-fill diagnostic.

Exact repaired parent example: replaying a winning exit inflated
profit factor from 2 to 4 and win rate from 50% to 66.7% while closed
position count stayed two. Orphan exits showed a closed position
without any fill, and reversed timestamps produced negative delay.
49 new tests failed on the parent and pass in the candidate; 165
focused tests passed. Original fields and all ten real simulator
fixture outcomes match exact parent output, with four new status
fields added. Strict full regression 2,714 passed, 5 skipped,
18 warnings (79.82s); compileall, port preflight, dependency and
wheel build passed. Wheel SHA256
`68cb96d056170475f1e4ed3d3b4f3c40aff450efbfda3c09556cf31d3772652d`.
Exact v0.3.103 hosted CI pending. No market data, sealed outcomes,
broker order or real execution evidence used.

F97 v0.3.103 exact head `3e38cb13c150afae4dcb774fbb600d517bd93d26`
passed all four hosted checks: research 53257564824, historical APEX
53257564857, media 53257564870, installer 53257565041.

F98 closes the historical paired quote episode timestamp gap.
The first eligible executable quote must occur strictly before the
declared horizon; an entry at/after it cannot also serve as an exit.
Exact Python integer binary searches and endpoint gaps avoid
mixed signed/unsigned rounding and overflow. After monotonicity
validation, unsigned 64-bit vector differences represent every
nonnegative gap exactly across signed zero and integer extremes.
Reject the entire comparison if entry/exit coverage fails; retain
same-millisecond source ordering and the original protective
geometry, execution side, cost assumptions and spread filter.

The exact parent falsely scored entry-at-horizon and allowed
overflowed signed timestamp gaps, and could misselect unsigned
timestamps or raise on negative/large Python endpoints. Candidate:
32 new tests (24 exact-parent failures), 75 focused, including
1,000 synthetic timestamp paths against an independent integer
linear-search oracle across signed/unsigned types. All outcomes
matched the exact parent on 1,000 ordinary valid synthetic episodes.
A 2-million-quote synthetic smoke kept the scan vectorized
(0.022s parent / 0.013s candidate, single local measurement).
No historical data, sealed forward evidence, changes in risk control
or order authority, or actual broker fills. Numerical price/ATR/cost
geometry and real implementation-shortfall validation remain open.
Strict full regression 2,746 passed, 5 skipped, 18 warnings
(76.82s); compileall, dependency check, 12 desktop-port regressions
and wheel build passed. Wheel SHA256
`527fef3b00997626dd5527aa50d35691ea2cbeb654030aa0597dc091aeea99fc`.
Exact v0.3.104 hosted CI pending.

F98 v0.3.104 exact head `83cb400bf67b6316e665549e3c9649237b2b37be`
passed all four hosted checks: research 53264275398, media
53264275403, historical APEX 53264275412, installer 53264275395.

F99 closes price and friction arithmetic integrity in the same
paired historical quote replay. Reject nonfinite or nonpositive
ATR-derived protection and geometry collapsed by binary64 rounding.
Compare executable quotes directly against the stored stop/target
price, so an exact rounded level touch no longer misses because of
subtraction error. The original 1.5 ATR and two-risk target, fee
assumptions, spread gate and quote chronology are retained.
Only the handful of terminal outcome metrics use exact rational
arithmetic on finite binary64 prices, risk and fees, converting to
binary64 once at publication. This avoids intermediate overflow,
subnormal absolute-fee underflow and inaccurate cancellation.
Outcomes with nonrepresentable net metrics invalidate the entire
paired comparison. An unrepresentably large fee distance cannot
arm break-even; a genuine original-stop touch is not relabeled.

Exact parent reproduced nonfinite protection and metrics, fee
overflow and silent fee loss, and missed exact price touches.
22 new tests, 20 exact-parent failures; 97 focused pass.
500 synthetic wide-exponent paths checked against a separate
1,200-digit Decimal oracle. In 1,000 ordinary synthetic episodes,
status, entry, exit and time are identical; maximum absolute net
metric changes 1.14e-13 bps and 1.78e-15 R, reflecting rounding.
A 2-million-quote smoke measured 0.063s parent / 0.023s candidate
(single local run; no performance guarantee). No market data, sealed
cohort, broker orders, or authority changed. Broker-calibrated
execution shortfall and genuinely independent stage 4 evidence
remain open.
Strict full regression 2,768 passed, 5 skipped, 18 warnings
(79.03s); compileall, dependency check, 12 desktop-port tests
and wheel build passed. Wheel SHA256
`2866642140a59b164c96410f7dd288327f3a0502535bc72f137e29d3d57ab585`.
Exact v0.3.105 hosted CI pending.

F99 v0.3.105 exact head `01331725ff919ff0040a60b53e5243b6cf9f73c6`
passed all four hosted checks: research 53269529053, historical APEX
53269529054, media 53269529021, installer 53269529027.

F100 hardens the existing historical quote validation script's
paired profitability summary. Validate each serialized four-arm
ExitOutcome before aggregating: required fields, three fixed cost
scenarios, finite positive execution prices, finite metrics, cost
monotonicity, compatible statuses, common entry/spread/horizon,
and fixed/break-even/gated arm relationships. An unavailable
window must be unavailable for every arm; an intentional spread
abstention remains distinct and does not erase the denominator.
An invalid pair invalidates all four summaries instead of silently
counting surviving arms. Sanitized quality status and null metrics
distinguish corrupt evidence from valid empty/no-fill histories.
Profit factor is the exact ratio of represented gains and losses,
with explicit no-trade, no-loss, flat, and unrepresentable states.
The existing per-variant fields and 0/6/12-bps protocol are retained.

50 exact-parent failures, 51 new regressions and 148 focused pass.
A 1,000-episode synthetic replay smoke produced 980 scored and 20
unavailable on the three common variants, 537 scored and 443
spread abstentions for the spread gate; legacy counts, dispositions,
spread medians and finite metrics preserved (max metric difference
1.11e-16). Complete JSON roundtrip verified. No market archives,
sealed forward outcomes, broker orders or authority changed.
Structural validation is not source attestation. Duplicate day/
episode identities and preregistered calendar/plan coverage remain
open; actual execution shortfall still unqualified.
Strict full regression 2,819 passed, 5 skipped, 18 warnings
(78.58s); compileall, dependency check, 12 desktop-port tests
and wheel build passed. Wheel SHA256
`99ce1f124a0416d44fb2dda398fd329db314d56616eb009436a24b7d0fe0df5e`.
Exact v0.3.106 hosted CI pending.

### F101 — v0.3.107: historical quote-test date and episode integrity

All four exact v0.3.106 hosted checks passed (research 53275736236,
historical APEX 53275736266, media 53275736232, installer 53275736272).
Prior milestone F100 is verified. F101 binds the existing diagnostic
summary to the CLI's predeclared ordered UTC date plan per symbol.
Duplicate, omitted, extra, reordered or partially identified days
invalidate the whole paired result, not just a single variant.
Episode metadata must match the existing M15 scanner's warm-up,
two-bar delayed entry, four-bar horizon and seven-bar spacing;
direction, ATR, quote count and observed exit times are checked.
An observed day with no episodes is distinct from an absent day.
Legacy bare pairs still support structural arithmetic checks but
never claim plan coverage. Unplanned identified rows are validated
without claiming planned coverage. This checks the declared date
perimeter and supplied episode identities, not independent source
attestation or proof that every eligible signal was supplied.

On the exact parent, repeating a day or its episodes increased the
synthetic scored count from 2 to 4 (3 to 5 total episodes), and
omitting a day silently reduced the denominator from 3 to 2.
49 exact-parent failures, 49 new / 160 focused tests passed.
100 synthetic days and 1,000 actual synthetic quote-replay episodes
retained all four legacy metric tables exactly: 941 scored and 59
unavailable per arm; strict JSON roundtrip succeeded. No market
archive, sealed outcome, order, or trading authority was accessed.
Stage 4 real implementation shortfall and profitability remain open.
Strict full suite: 2,868 passed, 5 skipped, 18 warnings (85.99s).
Compileall, dependency check, 12 desktop-port tests and wheel build
passed. Wheel SHA256 `d9082ca789fd35b42f40d387c623f1993117689f8fbee9d2961f65c5a01fa056`.
Exact v0.3.107 hosted CI pending.

### F102 — v0.3.108: historical quote archive observation and count integrity

F101 v0.3.107 passed all four exact hosted checks (research 53281823853,
historical APEX 53281823891, installer 53281823882, media 53281823908).
F102 uses the existing checksummed local archive reader. A quote archive
with zero observed rows or zero event timestamps in the intended UTC day
is rejected as unavailable evidence, not interpreted as a no-signal day.
Header-only and blank archives fail with a controlled ValueError.
Nonpositive exchange or transaction timestamps remain malformed.
Boundary events are permitted without assuming event and transaction
timestamps share a partition date. The actual in-day count is retained.

The existing paired summary checks all supplied archive counters, including
96 candle bars, a positive total quote count, in-day count bounded by total,
nonnegative event-time reversals and conflict bounds, and aggregate episode
quote count bounded by the observed in-day quotes. Orphaned/partial counts
fail closed; old receipts lacking only the in-day count can be summarized
but remain unqualified for archive counts. The CLI requires the new count
contract. Date-plan coverage and consistent archive counts are separate;
neither asserts completeness, source attestation, or actual execution.

The exact parent accepted a wrong-day-only quote archive as a valid empty
date and accepted a contradictory zero-total quote count. 44 new tests,
40 exact-parent failures, 204 focused passing. Checksummed synthetic ZIP
fixtures exercised empty, invalid, cross-midnight, missing-window and
complete scored replay paths. A separate 100-date, 1,000-episode synthetic
replay retained all four legacy summaries exactly (941 scored, 59 unavailable
per arm), with strict JSON roundtrip. No real market archive or protected
forward outcomes accessed, no order authority or execution change.
Strict full suite: 2,912 passed, 5 skipped, 18 warnings (86.66s).
Compileall, dependency check, 12 desktop-port tests and wheel build passed.
Wheel SHA256 `e06ebd37fc7e09747d3d56d6fad8e90fca3b0ebeeea0d9eb135d3fd3b1ff6f0c`.
Exact v0.3.108 hosted CI pending.
