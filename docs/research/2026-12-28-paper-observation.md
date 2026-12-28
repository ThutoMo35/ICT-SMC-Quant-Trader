# Prospective paper observation: 2026-12-28 13:39:26 UTC (15:39 CAT)

Executed the actual current `RuntimeFeed` and `UnifiedRuntime` against five read-only market data series, with separate hypothetical USD and USDT $10,000 books, max 0.5% risk, 1.5% daily limit and no leverage or broker orders. Recorded fresh quotes after bar retrieval; recorded decision time before any future outcome, no backdating. Latest fully closed M15 bars with actual ingestion-receipt cutoff, not retroactive per-bar arrival. A conservative temporary paper plan is not an order; no fitted/qualified model was supplied, so the runtime cannot authorize an entry. `require_top_down=True` checks higher-timeframe and M15 alignment before model invocation. Public connector data is not actual account data.

| Symbol / venue | M15 bars | Fresh quote age (s) | Spread (bps) | Actual Python scanner candidates on latest bar | Decision |
|---|---:|---:|---:|---:|---|
| BTCUSDT Binance USD-M | 800 | 1.014 | .020 | 2 bullish | Abstain: H4 bullish/H1 bearish, D1 neutral |
| ETHUSDT Binance USD-M | 800 | 1.032 | .065 | 1 bearish | Abstain: neutral H4/H1 |
| XRPUSDT Binance USD-M | 800 | 1.190 | 1.30 | 1 bearish | Abstain: D1 bullish/H1 bearish |
| EURUSD Tickerlayer FX | 62 | 1.820 | .656 | 1 bearish | Abstain: D1 stale, H4/H1 discontinuous |
| XAUUSD Tickerlayer commodities | 58 | .514 | 2.033 | 1 bearish | Abstain: native higher-timeframe history discontinuous |

**0 simulated intents/fills, 0 exposure, both hypothetical balances unchanged.** This is one prospective decision observation, not a full forward-test sample or profitable paper trading result. No trade was forced. Future outcomes cannot be backdated. A venue-specific verified session/holiday calendar is required to distinguish expected native bar closures from actual missing intervals; neither fabricated candles nor relaxed fail-closed checks are acceptable. Raw source payloads are not redistributed. See derived JSON receipt with source hashes, candidate IDs, timestamps, quote age and risk diagnostics.

Reproducible observation CLI: `python scripts/prospective_paper_observation.py --data-dir <authorized provider JSON directory> --output <local receipt.json>`; expects exact Binance kline payloads `BTCUSDT_M15.json` and `BTCUSDT_D1.json` etc, native Tickerlayer `EURUSD_bars.json`, `EURUSD_H1.json`, `EURUSD_H4.json`, `EURUSD_D1.json` and each symbol's `_quote.json`. Use current, authorized provider snapshots; quotes older than 15s abstain. This CLI records evidence from actual runtime, not a broker connection, does not invent a forecast, and is not a profitability simulator. Existing fixed-fixture synthetic execution job exercises order lifecycle separately.

## Defect resolved

The transport `RuntimeFeed.quote` previously accepted an unlabelled `Quote` and forwarded it into a fixed runtime, which could apply a wrong-instrument price accidentally. Exact explicit instrument and venue are now mandatory on the transport boundary and verified before runtime mutation. Regression tests reject cross-instrument and cross-venue quotes and allow the correct series. Direct isolated execution fixtures can still call `UnifiedRuntime.on_quote` with an implicit fixed-series context; the external transport is not allowed to omit identity.
