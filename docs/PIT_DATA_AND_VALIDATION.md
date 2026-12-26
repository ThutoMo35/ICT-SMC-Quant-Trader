# Point-in-Time Data & Validation Foundation

## Scope and safety boundary

This milestone adds dependency-free research primitives. It does not connect to MT5 or Binance, submit orders, implement an execution router, or authorize capital. Existing ICT/SMC scanner rules remain unchanged. Scanner evidence scores are not calibrated probabilities.

## Point-in-time semantics

```PointInTimeBar``` couples an immutable ```MarketBar``` to an availability timestamp. A datum is eligible only after it has been received and made available. ```align_higher_timeframe``` requires the higher-timeframe bar to be closed and received by the lower-timeframe decision instant. For example, a 4-hour bar beginning at 08:00 UTC is not eligible for a 5-minute decision before 12:00 UTC, even if its partial OHLC values are visible.

This is an in-memory contract. It is not yet a persistent revisioned PIT database. The existing repository data store must be inspected and integrated before claiming durable PIT storage.

## Features and alternative bars

```engineer_features``` creates causal log returns, rolling return z-scores, ATR, ATR-normalized range, volume z-score, close location and realized volatility. Each output is stamped with the source bar receipt time and a feature schema version. No future observation is used.

```fractional_difference``` implements fixed-width fractional differencing with explicit truncation. The order and truncation threshold must be selected using training data only and recorded in the feature schema.

```build_activity_bars``` supports volume, dollar and signed tick-imbalance proxy thresholds. With OHLCV inputs, signed imbalance is only a close-vs-open proxy; true aggressor-side imbalance requires tick/trade-side data. Unfinished trailing buckets are omitted.

Forex session flags are UTC diagnostics. Rollover defaults to a configurable 22:00 UTC center and a 30-minute window; this is not a universal broker schedule. DST and broker server time must be resolved from verified broker metadata before use as a hard trading filter.

## Validation

```purged_walk_forward``` creates expanding sequential folds and removes training labels whose outcome intervals overlap the test start. An embargo excludes observations around the test boundary. Supply correct label end indices; incorrect label horizons invalidate the protection.

```spread_adjusted_return``` applies half-spread at entry and exit plus proportional fees. It is a simple mid-price-to-executable-price approximation, not a queue, partial-fill, swap, financing or market-impact simulator.

Brier score and expected calibration error are supplied as calibration diagnostics. ```deflated_sharpe_ratio``` is an explicitly approximate probabilistic Sharpe calculation using the number of trials as a multiple-testing hurdle. It is not a full CPCV/DSR research suite and must not be represented as one.

## Remaining work

- Persist PIT observations, revisions, feature versions and provenance in the canonical database.
- Add DST-aware broker session calendars and verified rollover schedules.
- Build event-level spread/quote data contracts and spread-aware labels from actual bid/ask history.
- Implement CPCV, robust DSR with effective trial dependence, and purged/embargoed nested tuning.
- Build a scanner-event meta-label dataset with outcome horizons and costs; fit and calibrate a secondary model only after sufficient historical labelled data exists.
- Benchmark scanner and statistical baselines on the same cost-aware walk-forward folds.
- Add integration tests against real data adapters after their contracts are verified.

All model outputs remain advisory. A deterministic independent risk governor must remain the sole execution authorization authority and fail closed.
