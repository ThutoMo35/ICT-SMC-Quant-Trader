# Binance USD-M historical data → canonical research cycle

**Status:** read-only research integration; not production acquisition or trading.

The single entrypoint `ict_smc_quant.binance_research.run_binance_usdm_research`
composes already implemented components rather than creating a second parser,
scanner, feature engine or execution decision path.

| Existing component | Purpose | Connection | Regression evidence |
|---|---|---|---|
| `historical_data.parse_binance_usdm_klines` | Validate 12-field candles, availability, continuity and SHA-256 digest | Binance public USD-M REST klines payload | `tests/test_historical_data.py`, `tests/test_binance_research.py` |
| `research_pipeline.run_research_cycle` | Validate canonical bars and run scanner, forecasts and existing quantitative features | Validated `HistoricalBarBatch.bars` | `tests/test_research_pipeline.py`, `tests/test_binance_research.py` |
| `scanner.scan_bars` | Protected deterministic setup evidence | Called by research cycle | Existing scanner tests + end-to-end seam tests |
| `quant_evidence.ema_features` | Causal EMA features | Called by research cycle | Existing quant-evidence tests |
| `supertrend.supertrend` | Causal trend evidence | Called by research cycle | Existing Supertrend tests |

## Input and output contracts

* Input: the unmodified Binance USD-M `GET /fapi/v1/klines` 12-field records
  plus symbol, interval, UTC retrieval timestamp and UTC research issue timestamp.
* Output: `BinanceResearchResult(history, research)`; data quality, digest,
  immutable forecast/setup/feature events, and canonical data provenance.
* Historical `received_at` remains an **assumed** close-plus-delay timestamp,
  **not** an observed API receipt; the actual retrieval time is retained.
* Default gap policy is fail-closed. No incomplete or unavailable candle enters research.
* No authenticated API, order submission, broker execution or live-trading enablement.
* No data-dependent voter weight changes or automatic model promotion.

## Verification

```bash
python -m pytest -q tests/test_binance_research.py tests/test_historical_data.py tests/test_research_pipeline.py
python -m pytest -q
```

Expected regression assertions: closed bars only, provenance preserved,
deterministic research identity, quality-gate rejection of missing history,
future-data rejection, and exclusion of the last incomplete candle.
Do not claim any tests passed until the GitHub workflow or local runner executes.

## Measurable contribution and unresolved gates

* Reliability: count source records, accepted/excluded bars, gap count and
  missing candles; enforce chronology and availability.
* Observability: source SHA-256 digest, research cycle ID, retained source events.
* Not yet shown: transaction-cost-adjusted expectancy, broker fills, live streaming,
  tick coverage or statistically significant alpha. The connector is public read-only.
* Before a model can influence paper decisions, validate out-of-sample evidence,
  independence of votes and cost-adjusted expectancy. HCIDM and the independent
  hard risk governor remain the only authorized downstream decision interfaces.

For separate, explicitly sandbox-only public diagnostics, see
[Binance sandbox preflight](BINANCE_SANDBOX_PREFLIGHT.md). These snapshots
are not inputs to the historical USD-M research integration.
