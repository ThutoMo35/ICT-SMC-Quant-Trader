# BTC multi-timeframe historical challenger comparison
Requested 2016-12-28 to 2026-12-27; incomplete. Binance USD-M BTCUSDT OHLCV, 3 paginated requests per timeframe, deduplicated and sorted, OHLC bounds and cadence checked. 70/30 chronological split with boundary purge, 64-term causal fractional log-price filter, alpha 0/.15/.4/1, lookback 4/12/24, trend/reversion, 24 configurations per timeframe. Next open entry, fourth bar close exit, stride four; zero signal abstains. 6 bps round trip. Select by training net mean signed log return. Independent challenger, not repository scanner. ROI exp(sum net log returns)-1; drawdown on exit equity; profit factor on log returns. No actual fills, funding, risk sizing or tick HFT.

| TF | Start UTC | Candles | alpha | lookback | mode | train net bps | test n | wins | test mean net bps | ROI | DD | PF |
|---|---|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|
| M1 | 2026-12-24 21:00 |4500|.15|12|trend|-5.1705|336|86|-5.7971|-17.6986%|17.6986%|.2643|
| H1 | 2026-06-23 12:00 |4500|.4|24|trend|-3.4059|336|170|11.1085|45.2439%|13.0208%|1.2522|
| D1 | 2019-09-08 00:00 |2668|0|24|trend|65.8163|199|107|73.2256|329.3873%|19.1877%|1.5795|
All end 2026-12-27 23:59:59.999 UTC. Unequal test durations preclude direct cumulative ROI ranking. M1 and H1 fail training net expectancy and should abstain; H1 positive test cannot retroactively justify selection. D1 candidate requires fresh independent validation and buy-and-hold comparison. Next: matched time windows, cost-aware abstention, multi-asset data, bid/ask/tick execution, full scanner and risk governor, walk-forward. No changes to frozen prospective protocol or live settings. No raw data or executable source committed.
