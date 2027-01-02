# Milestone three: broker-account risk reconciliation

Date: 2026-12-28

## Prior milestone gate
The previous exact PR35 head `78914a15b181832bb065b6550933250e2da1d7c5`
passed the Windows installer, APEX Windows browser and research-engine CI
workflows. The isolated optional-media dependency audit still failed and is
quarantined. Continue the existing demo commissioning work without relaxing
any independent hard-risk or anti-martingale constraints.

## Implemented read-only account reconciliation
- Verify the already-paired MT5 demo account identity, terminal connection,
  currency and reported account mode before and after broker reads.
- Take two matching open-position, pending-order and policy-day deal inventory
  observations. Inconsistent/torn inventory, account mode change or unstable
  quote/contract aborts the capture. These are repeated, non-atomic observations.
- Calculate each supported holding's gross additional stop risk from the
  executable liquidation-side bid/ask; pending limit/stop orders use their
  reported entry as a hypothetical entry, not a guaranteed fill. Use the
  broker's read-only account-currency profit estimator and separately estimate
  pending margin. No order check, send, close or modification is called.
- Unknown/stale/missing-symbol, unsupported stop-limit, missing/crossed stop,
  invalid lot or price grid and unresolved currency conversion remain explicitly
  unvalued. Any missing component makes the corresponding aggregate unknown;
  oversize inventories are not treated as flat. Gross account-currency
  notional is limited to simple FX with matching profit/account currency.
- Record broker-reported balance, equity, margin used and free margin. Check
  their reported accounting identity. Do not subtract estimated pending margin
  from free margin a second time.
- Classify the reported policy-day deals into trade entries/exits and nontrade
  or unknown entries using actual terminal enum constants, not hardcoded
  guesses. Sum broker-reported profit, commission, swap and fee separately from
  nontrade cash/fee entries. History completeness is not asserted.
- The explicit local policy day is Africa/Gaborone. A flat sample within five
  seconds of policy-day opening with matching balance/equity/margin may anchor
  a **diagnostic observed** opening equity. It is not an authoritative broker
  baseline. Missing opening observations and nontrade or ambiguous cash
  flows invalidate observed daily loss. Observed sample peak gives a drawdown
  lower bound only, not the true all-time or intraday peak.
- Bind the risk evidence to the exact immutable inventory receipt in the
  existing SQLite database, reject mismatched/stale/tampered receipts, and
  invalidate evidence on newer inventory or session reset. The risk cockpit
  displays actual or unavailable fields and explicit blockers.

## Important limitations
Gross stop valuation does not include unverified spread changes, commissions,
funding, swaps, slippage or gap reserves. Stop execution is not guaranteed.
The snapshot is not atomic and actual complete prior equity/cash history has
not been established. A real local Windows MT5 terminal remains unconnected.
Consequently `broker_risk_ledger_reconciled`, real-demo execution and live
execution remain false even with a fresh account-risk receipt or complete
gross valuations. The durable reservations from milestone two remain fixture
only.

## Acceptance and next work
Exercise the actual account on the user's Windows demo host using read-only
reconciliation. Obtain broker-backed evidence of the risk-day opening and peak,
cash-flow completeness, cost/gap and contract multipliers, stable inventory and
actual account exposures. Only then bind the existing hard governor's durable
reservations to validated broker receipts, including reconciliation after any
ambiguous request and crash/restore. No actual broker order-check/send route
should be introduced until independent hard-risk proof exists. A strategy must
also demonstrate robust costs-adjusted independent forward evidence; the
negative historical scanner and unqualified models remain unpromoted.

Primary sources: [MetaQuotes order types](https://www.mql5.com/en/docs/constants/tradingconstants/orderproperties),
[deal properties](https://www.mql5.com/en/docs/constants/tradingconstants/dealproperties),
[account properties](https://www.mql5.com/en/docs/constants/environment_state/accountinformation),
[profit valuation](https://www.mql5.com/en/docs/python_metatrader5/mt5ordercalcprofit_py),
[margin valuation](https://www.mql5.com/en/docs/python_metatrader5/mt5ordercalcmargin_py).

## Local verification
- Focused broker account reconciliation / broker preview / durable inventory /
  HTTP manager suite passed after fixing a stale-quote cache edge case.
- Python compile, dependency consistency, and **534 full regression tests**
  passed (one unrelated pytest plugin deprecation warning).
- Production Next.js build passed; actual Chromium/loopback checks for all 19
  cockpits passed, including disabled account-risk control when no terminal.
- Separate connected **fake MT5** browser fixture passed: inventory, exact
  stop valuation and account-wide risk receipt, all with no order authority.
- Production npm audit reported zero known vulnerabilities in its scope;
  no new runtime dependency introduced. Optional media remains quarantined.
- New exact-head Windows CI remains pending until pushed and verified.

### Status refresh and risk controls (v0.3.20)

A hosted browser run on the documentation-only result commit exposed
a timing race: the reconciliation success message appeared before the
follow-up status request finished; an immediately requested preview
received the legitimate MT5 lock-conflict HTTP 409. Existing broker
locking and no-retry policy remain unchanged. Risk controls now block
while the page's status refresh is pending, including a synchronous
check before initiating a read-only POST. The real browser fixture
waits for the exact inventory receipt in the status projection and
deliberately holds an actual status transport to verify the controls
stay unavailable until it completes. It still verifies a competing
status poll during a long account-risk operation, archived evidence on
outage, and the real read-only success receipts without automatic
POST retries. No broker authority is relaxed.

Follow-up fixture repair (v0.3.20): the hosted APEX risk-browser run for
`8b4001b` failed in the Playwright interception callback with "Route is
already handled!" after the deliberate status hold was released. The
fixture now intercepts exactly one request and waits for its explicit
transport completion before any cleanup; callback errors are propagated
to the test. All four disabled-control checks, real backend response,
busy-lock, outage and no-order assertions remain. This is a test harness
repair only; it does not relax production risk guards. Hosted browser
verification is required before declaring the milestone passed.
