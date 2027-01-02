# Adaptive exposure and AutoLot (native demo diagnostic)

The owner explicitly requested replacing rigid 1x gross exposure with account
and market-conditioned sizing. The active native check command now generates
ICTSMC_NativeAdaptiveCheckProbe.mq5, a new challenge/version so the earlier
native source is not overwritten. The old policy remains solely as a
reproducible historical simulator/legacy Python fixture and control path;
the active native probe no longer rejects a position simply because its gross
notional/equity exceeds 1. There is still no execution route or live authorization.

## Independent risk design

Model/strategy scores do not control these risk limits. For each open position
and supported pending order, estimate gross account-currency notional and
loss to its protective stop with the existing native inventory logic. For
each symbol, 15 completed H1 bars (14 true-range observations, no forming
bar), current spread and quote freshness determine an adverse-move fraction:

    max(0.002, 2 * ATR14 / midpoint, 3 * spread / midpoint)

The 20bp floor, ATR/spread multipliers, 25% maximum used margin, 50% minimum
free margin and 50% commissioning utilization are explicit conservative
**diagnostic assumptions**, not established optimal trading parameters.
Insufficient history, nonfinite prices, unsupported currency/contract or
unprotected/unknown exposure -> abstain. Stress losses sum gross across all
instruments; hedges cannot cancel risk on optimistic correlations.
Maximum available stressed loss is the same independently governed 1.5%
nominal daily-risk ceiling for the diagnostic. This is not proof of actual
future gaps or a loss guarantee.

The dynamic candidate gross exposure ceiling derives from remaining adverse
loss budget divided by the candidate's adverse-move fraction; it may exceed
or fall below 1x, and may permit zero new exposure. Native OrderCalcProfit and
OrderCalcMargin calculate candidate dollar loss/margin per lot. AutoLot takes
the minimum of broker volume maximum, remaining 0.5% candidate stop budget,
aggregate 1.5% stop budget, remaining volatility-stress budget, and margin
headroom; reduces that theoretical size to 50% for a bounded commissioning
check and rounds down to valid broker increment. No rounding up to recover
losses or forced minimum lot. Revalue the chosen volume through actual
broker calculators before an OrderCheck. Recheck existing inventory estimates,
quote, contract and balance before and after any one check. Missing valid
evidence or insufficient capacity means blocked, not a request to lift limits.

The shared Python adaptive diagnostic supports observed peak/daily baseline
drawdown throttles and an optional independently validated fractional Kelly
risk ceiling. Historical strategy validation remains unqualified; no
production baseline/strategy authorization is attested. The execution lot is
therefore zero in all real diagnostic receipts. The simulation wrapper reuses
the independent original risk boundary with a computed capacity, not a new
trading authority. Prior fixture/legacy Python routes retain their conservative
fixed 1x ceiling until they receive and bind complete equivalent market
evidence; do not pass unauthenticated adaptive values to them or bypass them.

## Owner test

Install the versioned 0.2.4 package. The existing commands
`native-check-prepare` and `native-check-verify` now route to the adaptive
native script and use a different challenge namespace. Use the actual demo
account and an already visible test symbol; allow MT5 to load H1 data for any
existing positions and the candidate. Compile ICTSMC_NativeAdaptiveCheckProbe
and paste the new challenge in its Inputs. A blocked existing stress budget,
missing volatility, or invalidated check remains legitimate evidence.
Never modify an existing position or reduce the stress floor to force a pass.
Results contain diagnostic maximum lot, chosen hypothetical lot, stress
budget, stress-implied leverage ceiling, native check result and explicit
zero authorized execution lots. No order submission.

Sources: [closed-bar CopyRates semantics](https://www.mql5.com/en/docs/series/copyrates),
[OrderCalcProfit](https://www.mql5.com/en/docs/trading/ordercalcprofit),
[OrderCalcMargin](https://www.mql5.com/en/docs/trading/ordercalcmargin),
[native OrderCheck](https://www.mql5.com/en/docs/trading/ordercheck).

For repeated commissioning, use the [local native diagnostic service](MT5_NATIVE_ADAPTIVE_SERVICE.md) after a one-time start instead of copying individual challenges. It uses the same risk calculation and never dispatches orders.
