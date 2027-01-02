> **Superseded for current native commissioning by [adaptive exposure and AutoLot](ADAPTIVE_EXPOSURE.md).** This earlier fixed 1x variant is retained for historical fixture/control evidence only.

# Native demo hypothetical order-check commissioning

The owner successfully compiled and ran the native read-only risk probe in
MT5 build 6416. The local account snapshot showed one protected, pre-existing
USDCAD position, no pending orders, gross remaining stop risk 0.537% of equity,
and no authority to alter or submit orders. The consumed receipt was rejected
on repeat. This native observation does not establish official day baseline,
commission coverage, live order authority or portfolio eligibility.

This independent native check uses the same risk-probe inventory and exact-demo
scope primitives, generated from the packaged risk source. It inserts the
canonical independent governor's fixed maximum gross limits (0.5% candidate
stop risk, <1.5% aggregate stop risk, <=1x gross notional/equity). The MQL5
preflight independently re-enumerates all existing positions and supported
pending orders, refuses unknown stops/quote or contract data, values gross
notional for supported linear FX/CFD contracts in account currency (otherwise
abstains), uses broker-calculated stop and margin estimates, and compares
inventory, exact quote, selected symbol contract, account and balance before and
after the optional native OrderCheck call. No OrderSend, modification, close
or trade-dispatch path exists. One attempt is staged before calling the broker;
interruption cannot lead to a blind retry on the same challenge.

The candidate is a **hypothetical commissioning probe**, not a strategy signal:
minimum broker lot, operator-selected buy/sell direction and symbol; deterministic
protective distances from live quotes, minimum stop distance and tick size.
The test checks the terminal's actual available fill and order mode. When the
existing gross exposure is already above 1x or risk is unavailable, the probe
records a blocked result without calling OrderCheck. In particular a typical
5.98-lot USDCAD position in a USD account may itself exceed 1x; only the broker
contract measurement establishes this. Do not modify a user's existing position
to make an engineering test pass. If needed, use a separately authorized,
appropriately scoped clean demo account.

Server-clock freshness is a conservative local comparison (5 seconds); no UTC
freshness assertion. Successful native result requires return boolean and zero
retcode, stable quote/inventory/contract and adequate reported margin. Even a
success does not guarantee execution; no baseline, durable reservation, cost/gap
model, strategy or forward-performance gate is satisfied by this local file.
All outputs remain non-authorizing. The script must be compiled and run on
the owner Windows terminal; hosted Python fixtures test generation and receipt
validation, not the native executable.

## Run

```powershell
& $python -m ict_smc_quant.broker_cli native-check-prepare --mt5-data-dir $data
```

Enter exact demo server/login and the hypothetical test symbol/side. Compile
ICTSMC_NativeCheckProbe.mq5, refresh MT5 Scripts, drag it to the demo chart,
paste the challenge into Inputs, then within two minutes:

```powershell
& $python -m ict_smc_quant.broker_cli native-check-verify --challenge (Read-Host 'Challenge')
```

A blocked/rejected/invalidated result is useful engineering evidence and not
permission to disable the terminal safeguards or weaken the risk policy.
Do not change auto-trading controls to force a successful test.

References: [native OrderCheck](https://www.mql5.com/en/docs/trading/ordercheck),
[OrderCalcProfit](https://www.mql5.com/en/docs/trading/ordercalcprofit),
[contract and execution constants](https://www.mql5.com/en/docs/constants/environment_state/marketinfoconstants).
