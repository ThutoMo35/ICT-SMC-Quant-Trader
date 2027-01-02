# Read-only historical broker exit audit

The paper execution engine and this historical audit use the same executable
quote-side protection predicates. A long closes on Bid; a short closes on Ask.
See [MetaTrader 5 trading principles](https://www.metatrader5.com/en/terminal/help/trading/general_concept).
A Forex Bid chart touching the target of a short is not evidence that the Ask
triggered it. A recorded threshold crossing is not proof of server receipt,
fill, order priority, account execution or a broker defect.

## Collect evidence

In MT5, open View > Symbols (Ctrl+U), select the exact instrument, choose
Ticks, request the period covering the entry through the actual closure, and
export CSV. Use the MT5 History/Journal for actual opening, modification and
closing details. Confirm the tick export clock offset rather than assuming
it matches the PC or Journal clock. Use a normalized CSV with timestamps
containing timezone offsets, or the raw MT5 split DATE/TIME/BID/ASK export
(tab, semicolon or comma separated). Sparse changes can only carry forward a
known side when the numeric MT5 flags prove that side did not change.
Unknown initial prices, missing changed sides, crossed quotes, malformed
rows and chronology violations are rejected, not filled from OHLC.

Example (illustrative dates/prices only, PowerShell):

```powershell
& $python -m ict_smc_quant.broker_exit_audit --ticks 'D:\FX-Ticks.csv' --symbol EURUSD --side sell --opened '2026-01-02T11:00:00+02:00' --closed '2026-01-02T12:00:00+02:00' --entry 1.1000 --target 1.0980 --actual-close 1.0990 --initial-stop 1.1020 --stop-change '2026-01-02T11:30:00+02:00=1.1010' --tick-offset '+02:00'
```

Use only the confirmed offset of the file, not the example value. Timestamp
boundaries are excluded because event ordering there is unknown. Stop
amendments at the exact quote timestamp are marked ambiguous; distinct
same-millisecond quotes keep file order. The audit reports first executable
target/stop observations, first chart-only short target touch, minimum and
maximum liquidation-side prices, quote count, timestamp gap threshold and
file hash. It does **not** certify the completeness of the broker's quote
history, an actual fill or fault, and a missing crossing cannot establish
that it never occurred. An unverified user-reported closure is not imported
into the strategy's training or risk ledger as a system-generated trade.

No credential, broker connection, market order, position modification, or
risk authorization is needed. The existing native check-only service is
unchanged.
