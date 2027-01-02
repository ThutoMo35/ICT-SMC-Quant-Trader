# Milestone two: durable risk reservations and broker valuation
Date: 2026-12-28

## Scope and safety
The first milestone's exact head ddd8f91fbdca2298845835a9e0ce3e8adbbfefda passed
Windows installer regression, APEX Windows integration, and research-engine CI.
The isolated optional-media security audit failed and remains quarantined.

The second milestone implements a persistent **fixture** risk ledger using
the existing `ReservationBook` and hard risk evaluator, plus read-only actual
MT5 valuation. This is an advancement toward demo commissioning, **not the
release of a live or actual demo order route**. No code here dispatches orders.

## Implemented components
- `DurableFixtureRiskBook` holds an exclusive SQLite writer transaction while
  replaying the canonical existing governor, validating policy and appending
  an account-scoped immutable decision event. No parallel risk formula.
- Fixed fixture policy ceilings (0.5% per trade, 1.5% daily loss, 5% drawdown,
  1x gross leverage, 30s freshness) cannot be loosened. No martingale. Baseline
  cannot be reinitialized to erase losses; new fixture day requires a verified
  separate baseline.
- Persistent aggregate risk, notional and margin reservations; idempotency keys
  with content-conflict rejection; per-account isolation; concurrent reservation
  serialization. Unknown/partial lifecycle preserves the risk hold, unresolved
  outcomes block later risk, and rejected reauthorization latches a durable halt.
- Fixture lifecycle receipts are joined to the risk journal before completing
  fill/release/settlement. Exact deal quantities, weighted prices and costs are
  used; unsupported partial close keeps the full conservative reservation.
  Replay of the existing governor restores the post-loss sizing ceilings.
- MT5 risk valuation validates exact paired demo identity, exact symbol and
  allowed direction, lot bounds/step, tick-size grid, current bid/ask freshness
  and stop/target distance. It calls only the read-only broker estimators
  `order_calc_profit` and `order_calc_margin`, rechecks identity and quote,
  and separately labels account-currency gross loss, potential gross reward,
  gross R:R, estimated margin, and available notional. It does not call
  `order_check`, `order_send` or any modification method.
- Valuation receipts are immutable in the same local SQLite telemetry store.
  A receipt links to recent, same-account inventory evidence if available, with
  unverified/freshness blockers otherwise. The Risk governor cockpit exposes
  the real read-only valuation endpoint. Without a healthy demo connection
  the control stays disabled.

## Test and promotion boundaries
Fixture validation covers concurrency, persistence/restart, account isolation,
idempotency, ambiguous submission, partial and full fills, settlement, loss
ceiling, invalid reset, stale quote, wrong mode, mismatched symbol, invalid
volume, stop grid, inconsistent broker valuation, and quote/account changes.
The real loopback HTTP endpoint rejects cross-origin requests and has no order
route. The browser fixture is explicitly a fake terminal; it exercises actual
backend and frontend code while never connecting to a broker.

Broker valuation excludes commissions, swaps, gap risk, slippage, offsetting
margin and full account inventory risk. It does not independently establish
broker-day start/peak equity, cash-flow-adjusted drawdown, actual pending/fill
reconciliation or reserved loss for non-fixture accounts. Consequently the
gate `broker_risk_ledger_reconciled` remains false, even with complete
read-only valuation. Actual local Windows MT5 setup was not connected during
implementation. The protected ICT/SMC baseline and existing promotion gates
are unchanged.

## Next milestone
Complete the real demo-only hard risk eligibility boundary: independently
verified day/peak equity and cash flow, exact actual position/order valuation,
broker-specific fees/gaps, open risk and margin, then bind durable reservations
to authoritative account and symbol contracts. Only after independent safety
reconciliation and true demo terminal tests may broker order checks and
lifecycle commissioning proceed. Unknown receipt states abstain and do not
free risk. The negative historical strategy edge must remain unpromoted.

Primary MetaQuotes references:
- [Account modes](https://www.mql5.com/en/docs/constants/environment_state/accountinformation)
- [Latest quote fields](https://www.mql5.com/en/docs/python_metatrader5/mt5symbolinfotick_py)
- [Profit estimation](https://www.mql5.com/en/docs/python_metatrader5/mt5ordercalcprofit_py)
- [Margin estimation](https://www.mql5.com/en/docs/python_metatrader5/mt5ordercalcmargin_py)
- [Order check (different from valuation)](https://www.mql5.com/en/docs/python_metatrader5/mt5ordercheck_py)

See [deployment acceptance matrix](DEPLOYMENT_ACCEPTANCE_MATRIX.md) for the
full staged release contract.

## Local test evidence
- Python compile and dependency consistency passed.
- Full local regression: **517 passed**, one unrelated pytest plugin deprecation.
- Next.js production build: passed.
- Actual Chromium/loopback backend full cockpit suite: passed.
- Actual Chromium/loopback fake MT5 server: read-only inventory receipt and
  separately linked stop/target/margin valuation receipt passed; order authorization false.
- Updated Windows APEX CI now runs both disconnection and simulated-terminal
  browser scenarios. Exact new commit CI must pass before the next stage.
- No new runtime dependencies added; optional media remains quarantined.
