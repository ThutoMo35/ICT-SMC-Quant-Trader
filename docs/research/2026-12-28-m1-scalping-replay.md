# M1 scalping challenger replay — 2026-12-28

Research only; not the frozen prospective issue #28 protocol. Requested annual replay is incomplete. Binance USD-M futures 1m OHLCV, 2026-12-23 20:00 UTC through 2026-12-27 23:59:59.999 UTC, 6000 contiguous candles per asset, 24000 total; deduplicated timestamps, checked OHLC bounds and cadence. Independent JS challenger, not repository scanner. 70/30 chronological split, crossing trades excluded, 64-term causal fractional difference of log close, alpha {0,.15,.4,1}, lookback {4,12,24}, trend/reversion signs, 24 configurations per asset. Signal at close, next open entry, fourth bar close exit, stride four, zero signal abstains. Training mean net signed log return selects configuration; cost 6 bps round trip. Full-notional exponential compounding is illustrative, not risk-governor sizing.

| Asset | alpha | lookback | direction mode | train net bps | test n | wins | test net bps | ROI | max drawdown |
|---|---:|---:|---|---:|---:|---:|---:|---:|---:|
| BTC | 1 | 12 | trend | -5.4871 | 449 | 110 | -5.4390 | -21.6679% | 22.2827% |
| ETH | 1 | 12 | reversion | -5.1146 | 449 | 100 | -6.1213 | -24.0312% | 24.0312% |
| SOL | .15 | 4 | reversion | -5.5368 | 449 | 121 | -6.2173 | -24.3578% | 24.3578% |
| XRP | 1 | 24 | reversion | -4.6900 | 440 | 115 | -6.4167 | -24.5978% | 24.6003% |

1787 held-out evaluations, 446 wins. All configurations rejected: even best training configurations have negative net expectancy. Future tuning: include no-trade comparator, cost-aware entry thresholds, liquidity/structure and regime filters, walk-forward validation with untouched future data, bid/ask and latency modelling, dynamic exits and risk governor validation. No promotion, orders, account access or changes to frozen protocol. Full year M1 requires 525600 candles per asset, paginated acquisition and persistent data storage. No tick-level HFT, funding, actual fills, other providers or uploaded datasets evaluated. No source code or raw candle artifact committed in this run.
