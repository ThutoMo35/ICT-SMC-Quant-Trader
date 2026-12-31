# Spot sandbox reset-accounting fixture

Binance Spot Testnet can reset virtual assets and erase pending/executed
order history while retaining API keys (see [official testnet FAQ](https://developers.binance.com/docs/binance-spot-api-docs/testnet/general-info)).
A reset is not a trade, a recovery of prior losses, or a return. An unexplained
balance change/history disappearance cannot by itself confirm a reset. This
policy is scoped to Spot sandbox, not inferred for USD-M Futures or MT5.

## Implementation boundary

`TelemetryStore.record_spot_epoch_fixture(fixture_id, observation)` and
`spot_epoch_fixture_review(fixture_id)` reuse the **existing SQLite
operational_events audit journal**, transaction handling, event digest and
backup/restore schema. No additional database or trading ledger. This is an
explicit synthetic fixture for one positive initial virtual USDT quote-cash
baseline, complete net closing records, and no other cashflows. It is not an
actual spot multi-asset account valuation, real order/fill reconciliation,
exchange reset detection, or broker authority. Existing account/closed-trade
and independent risk reservation records remain untouched. The fixture
scope is hashed; source, product, mode, currency and event identity are
separate from actual broker and paper-forward scorecards.

- Validate exact fixture scope, UTC chronology, bounded finite exact-decimal
  strings, complete-history flag, unique closed-event identities, and
  complete cumulative history. For continued epochs require exact old
  record prefix and balance = baseline + sum of observed fixture net P&L.
  Incomplete/missing/changed history, prior-epoch ID reuse, or unexplained
  balance changes quarantine continuity. Preserve prior accepted records.
- Corroborated **synthetic-only** reset marker must reference the current
  prior epoch and latest unresolved discontinuity receipt, with explicit
  marker ID and reset time after last accepted observation and before or at
  discontinuity. Require complete empty new history and a positive observed
  baseline matching that discontinuity. No reset on simple restart or
  unchanged credentials; no automatic risk reset/authorization. A later
  complete matching history can instead reconcile the same fixture epoch.
- Store append-only hashed observations linked to the previous receipt under
  a writer lock; exact old receipt replay is idempotent across resets. On
  read, replay and verify integrity, scope, chronology and event metadata.
  Restore preserves exact result; hashes are local, not attested proof and
  cannot establish a deleted final suffix without an independent anchor.
- Expose individual epoch known net and within-fixture return; a clean new
  epoch with no records has no performance return. Uninterrupted return is
  unknown after any reset or unresolved break. The known net subtotal
  across epochs is not a continuous account return. No opening balance or
  replenishment is booked as a trade gain.

## Executed synthetic case

[Fixture receipt summary](research/2026-12-31-spot-reset-fixture.json).

| Step | Equity/cash evidence | Known fixture trade P&L | Uninterrupted return |
|---|---:|---:|---:|
| Positive initial baseline | 1,000 | 0 (no records) | unavailable |
| Known closed loss | 900 | -100 | -10% |
| History disappears, balance reloads | 1,000 (unexplained, not accepted) | -100 | unknown |
| Explicitly corroborated synthetic reset | New epoch baseline 1,000 | -100 (old epoch retained) | unknown |
| Old exact receipt replay | No new state | -100 | unknown |
| Prior event ID reused in new history | Quarantined | -100 | unknown |

The artifact contains five immutable events and six review steps (one
idempotent replay); no actual account options or broker closed records.
Fixture tests also verify missing/corrupt receipts, wrong product/mode,
invalid values, conflicting concurrent writers, uncorroborated reset, scope
isolation, restored complete history, and backup/staged restore.

Actual Binance Spot Testnet read-only account commissioning, full asset
valuation and cash-flow/fee reconciliation, genuine account-specific reset
corroboration, fresh broker evidence, execution and independent risk remain
separate unverified gates. No credentials, order APIs or live deployment.
