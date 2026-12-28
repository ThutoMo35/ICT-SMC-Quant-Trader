# Native MQL5 demo risk reconciliation observation

The first native file probe was compiled successfully on the owner's actual
Windows MT5 build 6416 (0 errors, 0 warnings), returning an exact matching demo
account, an existing open position and an XAUUSD quote. Neither official
Python IPC nor native MCP authentication worked. The existing position was
not placed by this system; no advice here modifies or closes it.

The new one-shot risk probe enumerates the already authenticated demo
account's entire open position and pending-order inventory twice, rejecting
changed rows, counts or identity; native OrderCalcProfit estimates gross
account-currency loss from entry to stop and **remaining** loss from the
current liquidation quote to stop. For supported pending orders, remaining
loss is entry-to-stop conditional on fill; stop-limit or unknown order types,
missing or breached stops, invalid quote and calculation failures are marked
unknown. Aggregate risk is null if any estimate is missing, never assumed
zero. Position/pending counts and volume are independent of strategy
attribution. No position-management or order-execution method is implemented.

Broker-server day deal summary reads native HistorySelect and classifies buy/sell
deals (profit + commission + swap + fee), explicit balance/credit and other
cash adjustments, and other types separately. An unavailable history is not
an empty history. It is not the UTC/CAT risk-policy day, not independent
verification of history completeness, fees/tail cost/gap or equity baseline.
The snapshot is local-file-unattested; native calculation and exact scope are
useful but no broker risk-ledger authorization, reservation, order check or
order send is derived. Quote-time freshness remains unverified. Calculate
risk in account currency, not pips, and do not use it as live risk authority.

## Operator commissioning

Use the known MT5 data folder from the first successful probe:

```powershell
$python = 'D:\ICT-SMC-Demo-Test\.venv\Scripts\python.exe'
$data = Read-Host 'MT5 data folder (path only)'
& $python -m ict_smc_quant.broker_cli native-risk-prepare --mt5-data-dir $data
```

Enter the exact demo server and login (no password). Compile the staged
ICTSMC_NativeRiskProbe.mq5 in MetaEditor; require zero errors. Run it from
MT5 Navigator > Scripts using the new Challenge. Within two minutes:

```powershell
& $python -m ict_smc_quant.broker_cli native-risk-verify --challenge (Read-Host 'Challenge')
```

The Python receipt validates mode, challenge, age, row count, duplicate
tickets, type consistency, stop geometry and finite amounts; raw local
position tickets and login are not returned in the printed JSON. One-use
marker prevents accidental replays. The actual MQL5 risk executable requires
compile and run evidence on the owner terminal; hosted regression uses
fixtures. The first native probe is unchanged and its results cannot be
reused. Local common-folder files contain demo information and are not uploaded.

Official references: [OrderCalcProfit](https://www.mql5.com/en/docs/trading/ordercalcprofit),
[account properties](https://www.mql5.com/en/docs/constants/environment_state/accountinformation),
[order properties](https://www.mql5.com/en/docs/constants/tradingconstants/orderproperties),
[HistorySelect](https://www.mql5.com/en/docs/trading/historyselect).
