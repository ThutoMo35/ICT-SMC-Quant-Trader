# Broker and operational telemetry integration

## What is connected in this milestone

The broker manager now persists observations into a local SQLite database in WAL mode. Default path:

`~/.ict_smc_quant/telemetry.sqlite3`

Override with the `ICTSMC_TELEMETRY_DB` environment variable. The manager remains loopback-only and demo/read-only.

### MT4
The existing paired MT4 EA heartbeat now feeds persistent account snapshots and operational events:
- balance, equity, free margin, currency and leverage;
- broker/server labels and a pseudonymous account key;
- terminal ping, local bridge round-trip duration, heartbeat timing and derived jitter/health state.

MT4 closed-trade history is not yet ingested. MT4 broker server timestamps need an explicit timezone/DST conversion policy before they can be safely represented as UTC. This release intentionally does not guess that conversion.

### MT5
When an MT5 demo terminal is connected, the manager persists account snapshots and polls the broker's recent deal history. Closing deals are ingested idempotently by deal ticket. Broker-reported profit, commission/fee and swap are preserved as signed components and normalized to the cost convention used by the existing performance calculator.

Important limitations:
- MT5 history ingestion is best-effort and depends on the terminal returning history.
- A closing deal is a deal-level observation; partial exits are separate records, not silently merged into a reconstructed round-trip position.
- Strategy attribution remains `unattributed` unless a trustworthy mapping exists. Magic numbers are not guessed into strategy IDs.
- Spread and slippage are not reliably available from this history path; records are flagged as incomplete-cost observations. Net P&L is therefore explicitly labelled `PARTIAL_COSTS_NOT_FINAL` where appropriate.
- Broker-reported values are in the account's deposit currency. Cross-currency aggregation is not implemented.

## API
- `GET /api/status` includes a compact telemetry summary.
- `GET /api/telemetry/summary` returns persisted data counts and the latest account observation, including a pseudonymous account key.
- `GET /api/telemetry/performance?account_id=...&starting_equity=...` returns metrics for one account only; optionally add `&strategy_id=...`. It rejects mixed-currency history rather than combining unlike balances.

The store provides Python methods for recording account snapshots, normalized closed trades and operational events, querying closed trades, and computing account-/strategy-scoped performance metrics. Cross-account and cross-currency P&L aggregation is deliberately prohibited.

## Data quality and privacy
- SQLite writes are idempotent using event keys; duplicate heartbeats/deal tickets are ignored **within the canonical account scope**, not globally.
- MT5 history reads are throttled independently per terminal/server/login identity. The paired demo identity and cached deposit currency must match before and after the read. Detected changes discard the batch and invalidate the local snapshot; previously recorded rows remain untouched. The terminal API is not atomic, so this is not broker attestation.
- Account login numbers are not written into raw JSON payloads. A deterministic pseudonymous account key is used to join observations for the same terminal/server/login.
- Strategy attribution is never inferred from broker name, instrument, or magic number without an explicit mapping.
- Missing costs remain marked incomplete; unknown is not treated as zero-cost evidence for promotion.
- Synthetic, backtest, demo and live sources must be separated in downstream analysis. This milestone accepts demo terminal telemetry only through the existing pairing/connect paths.
- The database is local and should be protected with OS account permissions, backups and retention controls. No cloud upload is performed.

## Self-improvement integration boundary

This telemetry store is the evidence source for the next adapter layer. It does not itself generate candidate strategies or promote them. The self-reengineering pipeline must consume only quality-checked, time-bounded evidence and retain source, account, strategy attribution, currency, cost coverage and sample-size metadata.

No automatic live trading, order placement, modification or cancellation is added. The independent hard risk governor remains separate and unchanged.

## Validation still required on real terminals

CI can validate schema, deduplication, metric normalization and mocked ingestion. It cannot prove broker data correctness. Before relying on results:
1. Pair an MT4 demo terminal and verify heartbeat snapshots and jitter.
2. Connect an MT5 demo terminal and compare ingested closing deals with terminal account history.
3. Test partial closes, commissions, swap, fees, duplicate polling, reconnect and terminal clock behavior.
4. Reconcile broker history totals against statement exports.
5. Implement explicit MT4 broker-timezone configuration and strategy-ID mapping before enabling MT4 trade-history performance analytics.

### Strict account performance contract

The account endpoint requires one known account and a finite, positive caller-supplied equity
baseline; the baseline is explicitly unverified. An unknown account returns HTTP 404,
whereas a known account with no matching trades returns HTTP 200 with NO_TRADE_DATA.
Metrics and cost coverage use the same SQLite read snapshot; mixed account currencies are
rejected. No broker or strategy attribution is inferred from these metrics.

Profit factor is the sum of positive net closed-trade P&L divided by the absolute sum
of negative net closed-trade P&L. It is a finite number with FINITE status when there
are losses (including zero for losses only). Otherwise it is JSON null with status
NO_LOSSES, NO_WINS_OR_LOSSES, or NO_TRADES. Undefined win rate, expectancy, conditional
averages, drawdown and Sharpe are null where observations are absent or insufficient.
Net P&L based on partial reported costs retains PARTIAL_COSTS_NOT_FINAL.
Non-finite trade inputs, overflow and invalid equity are rejected; the HTTP response
serializer never publishes NaN or Infinity. Closed-trade drawdown is not intraday
marked-to-market drawdown. Sharpe per trade uses net cash outcomes, not annualized returns.

### Account-specific Portfolio

The local dashboard's Portfolio cockpit reads /api/telemetry/accounts and
/api/telemetry/performance through a fixed same-host backend proxy. Account
options use pseudonymous canonical IDs and include accounts observed only
through closed records; latest recorded snapshot is not a current connection.
The account list is bounded to the latest 100 with total count, platform,
currency, observation time and record count. No login or server is projected.

Select an observed account, enter the starting equity for its observed history
and optionally filter by unattributed records or an exact recorded strategy tag.
Changing account clears equity and previous results; changing any filter cancels
the superseded request and clears its results. The baseline is caller supplied,
not official. Historical broker closing records may be partial deals and
reported tags do not prove system-generated execution. Known-empty and unknown
history, mixed/unknown currency, incomplete costs and undefined profit factor
are distinct. UTC-offset timestamps are normalized for chronological metrics;
timezone-missing records are rejected. No current or annualized return,
intraday drawdown or verified strategy return is inferred from incomplete data.

### Local paper attribution ledger (v0.3.11)

Pass an existing `TelemetryStore(path)` explicitly as `telemetry=` when
constructing the non-routing `UnifiedRuntime`. The runtime reserves through
the independent simulation risk book first, then appends the canonical decision
before accepting quotes. An unavailable ledger or exact previously recorded
decision cancels only that newly reserved simulated intent. Outcome receipts are
appended after genuine simulator settlement; a failed append does not interfere
with stops or targets, and the runtime excludes the label from learning while
returning its exact receipt and persistence-failure ID. Explicit recovery can
append the original receipt using `record_paper_outcome`, idempotently; it never
recreates an execution or retrospectively trains a model.

`TelemetryStore.paper_performance()` reads the local ledger after restart.
It groups by exact mode, cohort, account scope, strategy/version, configuration,
source fingerprint, model version, instrument/venue/timeframe, side, session,
regime, setup, horizon and currencies. It reports counts, unresolved decisions,
net/gross P&L, reported fixed cost, wins/losses/breakevens, expectancy and profit
factor (including explicit undefined status). The entry summary below
distinguishes unfilled orders from missing settlements. Only observed closures
contribute to P&L. A bounded report rejects oversize or
inconsistent evidence instead of silently scoring a partial sample. No annualized
or equity-path ratios are inferred from independent or overlapping episodes.
Reopening the database does not restore positions, reservations or case memory.
The local receipt hashes detect inconsistent evidence but do not attest origin
or verify broker fills. No broker order authority is added.

### Command Center paper scorecards (v0.3.12)

Portfolio now includes an independent, read-only paper ledger view. The
loopback Python and Next.js GET `/api/telemetry/paper-performance` routes
serve only validated aggregate evidence (not raw receipts or credentials).
A missing/corrupt report, more than 20,000 decisions or more than 256 distinct
scopes produces an explicit unavailable response, not a partial or stale
scorecard. A known empty ledger reports zero decisions and no profitability.
Rates and undefined ratios are checked again in the frontend before display.

Matching across historical, prospective paper, hybrid and simulation modes
requires *every* other scope dimension (including declared cohort, account and
currencies, strategy/model/configuration/source fingerprint, instrument, session,
regime and forecast horizon) to be identical. The view shows separate sample
counts and decision/exit time intervals, never combines P&L across modes and
does not imply independent or comparable chronological periods merely because
a label matches. The operator must still verify data provenance, independence,
costs and out-of-sample validity before evaluating a strategy. No broker
authority, automated trade, portfolio return or deployment approval is implied.

### Completed paper decision coverage (v0.3.13)

With an explicitly configured `TelemetryStore`, the serialized runtime records
each completed evaluation: safety-blocked, abstained, rejected or accepted.
It seals the exact primary input digest, observation clock, declared policy,
forecast and scanner availability, mode, cohort, account scope and market
context. A skipped scan has `candidate_count=null` (not zero); a skipped or
failed forecast has no member count. Only an observed empty scan or returned
empty forecast is counted as such. A validated model identity is recorded
only after its inputs pass scope and timing checks.

`TelemetryStore.paper_decision_coverage()` reports attempts by exact declared
policy and context, scanner and forecast attempts/skips, observed empty
results, accepted intents, risk-rejections, status and reason counts.
It refuses inconsistent or oversized histories. Identical retries cannot
inflate coverage, and inconsistent retries are rejected. Accepted attempts
link to an existing canonical paper decision, never create a fill or a P&L
label. If coverage cannot persist for a newly reserved simulated intent, that
intent is withdrawn. The entry ledger records the cancellation when writable.
If that write also fails, the decision remains unresolved. The
report explicitly counts decisions without linked coverage (including older
versions). Other failed coverage writes remain visible in the runtime result
but cannot be retrospectively inferred from the database. Invalid inputs
rejected before a runtime evaluation completes are also outside this
denominator. This is not complete opportunity coverage, an abstention
accuracy estimate, or a counterfactual missed-profit calculation.

`scripts/prospective_paper_observation.py --telemetry-db PATH --cohort-id ID ...`
can record future genuine completed decision observations in a separately
chosen local ledger; it identifies them as `PROSPECTIVE_PAPER`. An explicit
cohort ID is required when persisting. Earlier sealed observations are not
backfilled, and this does not change the separate frozen prospective benchmark
protocol or promote any model. No simulated entry is forced to obtain a result.

The Python loopback backend also exposes read-only GET
`/api/telemetry/paper-coverage` (no query parameters); it returns only aggregate
coverage, explicitly rejects more than 256 groups, and returns 503 for
corruption/unavailability rather than a misleading empty report. The Command Center
coverage display is a subsequent integration step.

### Command Center decision quality coverage (v0.3.14)

Portfolio now displays the coverage report independently from realized paper
scorecards and broker history. A read-only Next.js GET
`/api/telemetry/paper-coverage` proxies the existing loopback backend, verifies
counts, scanner/forecast denominators, reason and status totals, UTC intervals,
scope uniqueness and explicit absence of trade authority or missed P&L.
Only projected aggregate fields are exposed. The panel clears stale results
on refresh failures, distinguishes known empty coverage from unavailable
evidence, and shows accepted decision receipts that lack linked coverage.
Coverage groups display exact mode, declared cohort, policy, account scope,
strategy/version, instrument/venue, timeframe, session, regime, side, horizon
and currencies. They do not claim independent opportunities, model-level
win rates or the profitability of rejected setups. Accepted evaluation
fraction is explicitly not a winning-trade rate.

### Paper entry reconciliation (v0.3.39)

Use **Portfolio → Persistent paper performance** to see what happened after
the governor accepted an intent. The existing paper performance endpoint now
includes an `entry_summary` per exact scope. The ledger accounts for every
recorded decision in one of five categories.

| Evidence | Interpretation | Counts toward P&L |
|---|---|---|
| Fill and matching settlement | Closed simulation | Yes |
| Fill without matching settlement | Exit evidence missing | No |
| Expiry | The simulator observed the deadline before a fill | No |
| Cancellation | The order was withdrawn, invalidated or rejected on repricing | No |
| Neither entry nor settlement | Entry status unknown, including pending orders | No |

Unresolved decisions include the second and fifth rows. The fill rate is
unavailable while any entry status is unknown. When all statuses are known,
it divides the number of fills by recorded decisions. A decision followed by
an expiry and a second decision followed by a winning settlement yield a 50%
fill rate and a 100% win rate in that two-decision example. Each nonfill
contributes its first reason once. The local receipt retains all reasons.

Buy limits use ask and sell limits use bid. Delay starts at submission.
Spread in basis points is the bid-ask difference divided by fill price times
10,000. Improvement uses the submitted limit as denominator, with a better
price positive on either side. Net R divides realized net P&L by initial
cash risk at fill, including the cost and gap reserve. Favorable and adverse
excursions use observed liquidation marks and that same risk denominator.
A reserve is a risk budget. Only the fixed simulator cost is deducted from
gross P&L.

The existing one-minute limit lifetime is explicit in the policy digest.
The simulator checks the first eligible quote strictly after submission and
before expiry. A missed limit or excessive spread can leave the order pending.
A clock alone cannot establish a fill. Each new settlement must match the
recorded fill timestamp, price and initial cash risk. A legacy settlement
remains readable without a separate entry. Its bid-ask spread stays unknown.

A SQLite writer transaction protects the setup ID within account, series,
mode and cohort. A changed timestamp or model cannot reuse a setup in that
scope after restart. Historical duplicates are preserved. Separate experiments
need distinct cohort IDs. This protection requires a shared TelemetryStore.
Reopening the ledger recovers evidence only. It cannot resume a working
order, a position, a protective timer or a risk reservation.

If an entry write fails, the runtime exposes the original receipt and the
failed receipt ID. Protective exits still run. For explicit recovery, submit
the original `record_paper_entry` receipt first, then any matching
`record_paper_outcome` receipt. Replays are idempotent and cannot rerun a
trade or teach a model retroactively. Receipt hashes check local consistency.
All entries and exits here are simulated.
