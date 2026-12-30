# Daily-loss baseline: verified flat simulation day rollover

D5.1 (independent review follow-up). Prior exact draft
`6fa96fb02514f16492bd496bbfa9dac65b06a03e` (v0.3.29) passed all
three required hosted workflows; optional media remains quarantined.

The prior simulator could indefinitely retain yesterday's daily baseline
after refreshing an otherwise identical account snapshot. More seriously,
with a healthy previously flat account and a refresh 30 days ahead, it
could reserve new risk **without a verified new-day baseline**.
The durable fixture journal intentionally blocked a different UTC date.
The independent review is correct that a new verified baseline mechanism
was missing. It is not safe to reset losses based on clock elapsed.

## Contract

- `ReservationBook.rollover_day(observed, now)` requires the *next*
  UTC date's exact midnight, strictly forward in the simulator event clock,
  a trusted exact account observation with timestamp at that boundary,
  same projected values, healthy and not halted. It validates strict
  finite nonboolean cash, equity, and baseline fields. No time-only
  freshness renewal changes the risk-day identity.
- This deliberately limited scope is **flat only**: zero reserved loss,
  zero gross exposure, equity equal to free margin, no pending or filled
  intents, no open marks, no unknown loss history, no reconciliation in
  progress. Pending/filled positions are preserved by denial (not
  force-closed or revalued by guesswork). Existing protective exits remain
  available even if new-day entry evidence is missing.
- Only day baseline and observation timestamp advance; the lifetime
  peak including marked high-water state, all closed order history,
  hard limits, kill-switch state and permanent anti-Martingale ceilings
  survive. New reservations/fills require the verified UTC risk day.
- `DurableFixtureRiskBook.rollover_day` is fixture-only and appends
  one idempotent transition under its SQLite writer lock. The exact
  snapshot is compared with the journal projection; the latest
  lifecycle states must have no outstanding risk, unknown execution,
  mismatched closed/filled state or evidence newer than the boundary.
  Replay applies only accepted transitions and validates the stored
  result; rejected transitions leave projected risk unchanged.
- The trusted caller must capture the real simulator boundary at
  midnight. Missing boundary, stale/future or changed equity, skipped
  day, unresolved state and live account reject; do not backdate a
  midnight receipt. The code intentionally cannot roll an open or
  unverified account: that needs exact per-position marked valuation,
  reconciled pending and cash-flow evidence. No real/demo routing or
  reset of actual broker account risk. Actual broker policy day remains
  separately Africa/Gaborone and requires verified official baseline.

## Evidence

18 baseline red regressions: missing API, missing day guard and
refresh-only cross-day risk authorization. A fixture starts at 10,000,
settles a loss of 11, and rejects an additional 11 of same-day risk
with a 0.2% daily cap. At the reconciled midnight only, the new daily
baseline is 9,989; the high-water value stays 10,000. A same-sized
simulated intent is now eligible if every remaining gate passes;
larger size still receives post_loss_size_increase. A loss of 200 still
triggers lifetime drawdown after midnight; closing an existing overnight
exposure remains possible without authorizing new entries. Tests also
cover SQLite restart/idempotence, pending/filled/halted/unknown histories,
orphan lifecycle fills, duplicate day, wrong account, malformed values,
late/skipped/stale/future boundaries, and real account namespace rejection.

No change to scanner strategy, broker execution, risk thresholds or
sealed observations. This closes the verified-flat simulator path;
cross-day marked open exposure and actual broker-account reconciliation
remain unqualified. Do not trigger a real order or fake a baseline.

Local v0.3.30 verification: 46 targeted tests passed, full suite
1,088 passed and four optional skipped, compile/dependency consistency
and wheel build passed. Wheel SHA-256
`e166269020b46c1f9cf56d2228f3a817a552db5154d385384ca218440d99585c`.
Required exact hosted checks pending.
