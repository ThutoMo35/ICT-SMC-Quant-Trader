# Cohesive Research Pipeline

## Purpose

`research_pipeline.py` is the integration seam between the existing market
contracts, data-quality checks, deterministic ICT/SMC scanner and statistical
forecast baselines. It creates one reproducible research cycle and a common
event representation so downstream analytics can consume consistent outputs.

## Flow

1. **Input contract:** accept immutable `MarketBar` records for exactly one
   instrument, venue and timeframe.
2. **Data-quality gate:** reject open bars, duplicate event-time bars and
   non-monotonic timestamps. The pipeline does not silently sort, fill or repair
   market data.
3. **Point-in-time guard:** the cycle issue timestamp must be UTC and cannot
   precede the latest bar receipt timestamp.
4. **Parallel research outputs (deterministic functions):** run the existing
   closed-bar ICT/SMC scanner and naive-random-walk / historical-mean forecast
   baselines using the same input snapshot.
5. **Evidence identity:** compute a SHA-256 digest of the input snapshot and
   stable cycle/event identifiers. Record pipeline version, event time,
   instrument, venue, timeframe and payload digest.
6. **Research event stream:** emit `forecast_issued` and `setup_detected`
   events in deterministic order.

## Integration contracts

- `validate_market_series(bars)` returns a `DataQualityReport`.
- `run_research_cycle(...)` returns a `ResearchCycle` containing data quality,
  forecasts, setup candidates and immutable evidence events.
- The package exports the public pipeline contracts and functions.
- The source digest identifies the exact supplied bar snapshot; it is not a
  signature, external timestamp attestation or proof that the source is genuine.
- Cycle identifiers are deterministic for the same data, issue timestamp,
  horizon and scanner configuration.

## Safety and limitations

This is an in-memory orchestration seam, not yet a persistent event store,
distributed message bus, HCIDM implementation, risk governor or execution
engine. It does not connect to MT5, Binance, account data or order APIs. It does
not authorize, place, modify or cancel orders.

The setup score remains an evidence score, not a calibrated probability. The
forecast baselines are comparators, not trade signals. The existing ICT/SMC
rules are preserved unchanged; the pipeline wraps them rather than replacing
them.

## Next integration dependencies

- Persist raw bars, source metadata and emitted events in the canonical database.
- Add adapter-specific ingestion, idempotency keys and gap/late-data policies.
- Link events to strategy/rule/model versions and later account/order/fill IDs.
- Feed event evidence into HCIDM; keep the independent risk governor separate
  and solely responsible for any future execution authorization.
