# Historical market data validation

## Scope

This increment adds a pure parser for Binance USD-M Futures kline responses.
It does not make network requests, access exchange accounts, read credentials,
or create/modify/cancel orders. It does not change the protected ICT/SMC
scanner, baseline rules, forecast models, portfolio calculations, or risk
governor.

## Source sample used for the integration test

- Source: Binance USD-M Futures REST kline endpoint, GET /fapi/v1/klines.
- Symbol: BTCUSDT.
- Interval: 15 minutes.
- Requested start: 2026-12-20 00:00:00 UTC.
- Requested end: 2026-12-26 06:00:00 UTC.
- Retrieval timestamp recorded for the sample: 2026-12-26 06:10:14 UTC.
- Returned sample: 500 candles, from 2026-12-20 00:00 UTC through 2026-12-25 04:45 UTC.
- Validation: 500 accepted closed candles, zero duplicate open times, zero gaps, zero malformed OHLC rows.
- Fixture: tests/fixtures/binance_btcusdt_15m_20261220_20261225.csv.
- SHA-256 is calculated by the parser from the exact raw response rows and is asserted to be deterministic by unit tests.

The sample is real exchange market data. It is not synthetic, but it is only a
feed-integrity and software-integration fixture. No strategy profitability,
win rate, calibrated probability, or out-of-sample edge is inferred from it.

## Timestamp policy

Binance kline rows contain open time and inclusive close time, but not the
original time at which a particular client received the candle. The parser
therefore keeps the actual dataset retrieval timestamp in the batch manifest
and marks per-bar availability as an assumption:

assumed availability = close time + 1 millisecond + configured delay.

The default delay is 1,000 ms for tests and replay examples. It is an explicit
simulation parameter, not an observed Binance latency measurement. Robust
backtests must repeat evaluation under slower availability-delay scenarios.
Do not treat the assumed timestamps as live feed telemetry.

Only rows whose close and assumed availability times precede the retrieval
cutoff are returned. Partial/current candles are excluded. Timestamps are UTC.
The fixed-duration interval table deliberately excludes calendar-month 1M
candles because their duration is not constant.

## Validation behavior

- Require exactly 12 fields per USD-M kline row.
- Reject non-finite or malformed numeric values, negative volumes, invalid
  trade counts, inconsistent OHLC ranges, and incorrect close-time boundaries.
- Reject duplicate or out-of-order open times rather than silently sorting.
- Detect missing candles and misaligned gaps; strict contiguous mode fails closed.
- Retain source ID, venue, interval, retrieval time, availability assumption,
  and deterministic SHA-256 content digest.
- Mark market data as real and the availability timestamps as assumed.

## Replay boundary

The real-data test feeds the existing deterministic replay utility with closed
bars and the explicit assumed availability policy. It verifies chronological
forecast issuance and future-label evaluation only. It is not a strategy
backtest: no position sizing, spread, fees, funding, slippage, order fills,
broker execution, or hard risk governor simulation is included.

## Next gates

1. Add licensed MT5 CSV import with broker timezone/DST metadata and the same
   timestamp/quality contract.
2. Add Binance pagination and rate-limit-aware transport as a separate
   read-only adapter; keep transport separate from parsing.
3. Add full cost-aware strategy replay only after spread, fees, funding,
   slippage, fill assumptions, and the protected baseline rules are explicitly
   represented.
4. Build repeated purged walk-forward folds and fit calibration only on each
   training/validation window. Keep the final test block untouched.
5. Add paper-forward data reconciliation before any proposal can influence a
   demo decision. The hard risk governor remains the sole execution authority.

## References

- Binance USD-M Futures market-data documentation:
  https://developers.binance.info/en/docs/catalog/derivatives-trading-usds-margined-futures/market-data
- MetaTrader 5 Python rate-history documentation (UTC timestamps and terminal
  history availability):
  https://www.mql5.com/en/docs/python_metatrader5/mt5copyratesrange_py
