# Native MT5 quote and closed-candle commissioning

The existing adaptive check-only background service can now be extended with
a read-only market queue. The new source reuses the same exact demo scope,
native service guard and local producer lock. The old source and old check
protocol are unchanged. No new account credentials, Python IPC/TCP, manual
challenge entry, order send, stop amendment or broker trading route.

The new service copies one bounded, exact-symbol timeframe per request using
MQL5 CopyRates, identifies the current bar and excludes it from the selected
closed rows. D1 requests 320 previous bars and H4/H1/M30/M15/M1 160 each.
Captures actual terminal Bid/Ask and current point/tick size, stops/freeze
levels after reading bars. Returns partial/unavailable series as such, and
reports nonuniform bar intervals rather than manufacture missing candles.
Quote age is estimated against the terminal's calculated server clock only.
History is **raw server timestamp** data: server offset on the current
observation is estimated from local TimeGMT and TimeTradeServer, not used
to retroactively convert other dates across DST. UTC mapping, broker time
freshness attestation, actual fills and strategy/model qualification remain
unverified, so these snapshots are not promoted into an execution feed.

References: [MQL5 CopyRates](https://www.mql5.com/en/docs/series/copyrates),
[MqlRates structure](https://www.mql5.com/en/docs/constants/structures/mqlrates),
[TimeTradeServer](https://www.mql5.com/en/docs/dateandtime/timetradeserver).
A requested-history count is not full time coverage. Market Watch selection
is read-only with respect to positions; it may subscribe that symbol.
The new market queue never invokes OrderCheck; the old check queue remains
explicit and unchanged.

## Windows (once only)

Upgrade the local Python package to the pinned corresponding revision.
Stage the new service under the already installed MT5 data folder:

```powershell
& $python -m ict_smc_quant.broker_cli native-market-install --mt5-data-dir $data
$src = Join-Path $data 'MQL5\Services\ICTSMC_NativeAdaptiveMarketService.mq5'
Start-Process 'C:\Program Files\MetaTrader 5\metaeditor64.exe' -ArgumentList ('/compile:"' + $src + '"'), '/log' -Wait
Get-Content ([IO.Path]::ChangeExtension($src,'.log')) -Tail 10
```

Require zero compilation errors. In MT5 Navigator > Services, **stop**
ICTSMC_NativeAdaptiveService and start ICTSMC_NativeAdaptiveMarketService.
Do not run both: same lock guard prevents duplicate active service instances.
Original source is left intact so the original service can be restarted
if validation fails. No additional account sign-in is needed.

```powershell
& $python -m ict_smc_quant.broker_cli native-market-status
& $python -m ict_smc_quant.broker_cli native-market-run --symbol XAUUSD --timeframe all --state-dir 'D:\ICT-SMC-Demo-Test\market-snapshots'
```

The [native CLI exit-status contract](MT5_NATIVE_ADAPTIVE_SERVICE.md#windows-workflow)
also applies here: exit 0 means a diagnostic response, including a partial,
not-ready or timed-out observation, not broker readiness or execution.
Use the actual symbol spelling from the terminal. The command submits each
timeframe in sequence; quotes are separate observations, not an atomic
multi-timeframe snapshot. Cold history loading may time out; it never
repeats the same challenge. First inspect Journal and use
native-market-verify --challenge <reported challenge> to recover a late
fresh result if one exists, rather than delete queued evidence. The same
native check commands still work in the combined service.

Successful requests validate and consume local receipts, write optional
sanitized snapshot files only in the explicit folder, and report coverage
without uploading raw prices or account IDs. The backend read-only market
archive review checks consumed response hashes and current configured demo
scope, and returns the most recent coverage per exact instrument/timeframe
without exposing raw bars or bid/ask prices. Old history is not reported
as live quote freshness. All receipts are unattested local evidence.
No risk authorization or strategy promotion. Hosted fixture tests cannot
certify the real MetaEditor compilation/runtime; validate on the actual
Windows terminal before relying on the native data. Keep existing broker
protective SL/TP unaffected.

### ICT-SMC Command Center backend integration

The existing Execution cockpit now has a read-only native evidence panel
backed by the loopback `/api/native-evidence` endpoint. It reports local
heartbeat readiness, consumed check counts, archived market coverage, and
timestamp limitations. Neither raw account identity, equity, bid/ask
prices, nor candle rows are exposed by this projection. Refresh failure
clears old evidence instead of showing stale readiness. The existing
Optimization, Model voting and Backtesting cockpits use a separate
read-only `/api/validation-evidence` projection built from the hashed
committed aggregate research receipts; this is not current PnL. Missing
voice/API/news certificates and unverified execution remain explicitly
limited, not displayed as complete.

To refresh the packaged aggregate validation resource after a new recorded
study, run `python -m scripts.build_validation_summary` and verify the
generated resource against the underlying reports. This does not rerun
training, change thresholds or alter active broker state.
