# Institutional Readiness Audit — 2026-12-26

## Executive status

**Status: research prototype; not approved for demo execution or live trading.**

This repository currently contains deterministic research scanners, forecast baselines,
historical replay, broker policy/handshake foundations and risk analytics. It is not
yet an integrated institutional trading system. The existence of a metric or protocol
does not mean that it is connected to a data source, portfolio, account or execution
control.

This audit is based on the repository tree and source files on
`feat/institutional-risk-validation` at the time of writing. It is a code-structure
audit, not a penetration test, independent model validation, broker certification
or performance assessment.

## Verified capabilities

| Area | Present in repository | Boundary |
|---|---|---|
| Market contracts | UTC-aware immutable OHLCV bars with event/receipt timestamps and volume semantics | Canonical SQLite bars, research-event ledger and linked typed provenance graph are present; no connector ingestion service, quarantine or production database service |
| ICT/SMC scanning | Rolling-range IRL/ERL proxies, FVG, BOS and CISD displacement proxy | Not full discretionary dealing-range/CHoCH/order-block logic |
| CRT/ORB | Deterministic closed-bar scanners and timezone conversion | Exchange holiday/early-close calendars are external configuration |
| Forecasting | Naive random-walk and historical-mean baselines, EWMA volatility and empirical quantiles | No production forecast registry, calibrated probability service or model governance |
| Replay | Historical replay primitives | No verified licensed market-data corpus or full execution simulator |
| Broker connection | MT5 read-only handshake and OS-keyring abstraction | MT4 bridge unavailable; no Binance Futures adapter in this repository |
| Risk analytics | Trade-level metrics, historical VaR/ES, Sharpe/Sortino, drawdown, Kupiec/Christoffersen diagnostics, capped fractional Kelly and simple weighted shocks | Analytics are not a hard risk governor and do not model full portfolio/margin/liquidity exposures |
| Broker policy | Dated evidence and permission decision support | Not legal advice; evidence must match the exact contracting entity and current terms |
| Multimedia ingestion | Bounded mixed-file decoder for text, JSON, CSV, XML/HTML, Office files, optional PDF and image metadata, plus basic WAV metadata | No OCR, speech transcription, general video frame decoding or sandboxed AV transcoding; optional decoders need separate validation |\n| CI | Python 3.11 install, CLI smoke test, compile, pytest and pip check | No multi-version/platform matrix, coverage threshold, security/dependency scan or release attestation |

## Release-blocking gaps

### P0 — safety and execution authorization
1. **Independent hard risk governor is absent.** There is no single fail-closed component that evaluates account equity, daily loss, drawdown, gross/net exposure, correlated concentration, leverage, margin headroom, liquidation distance, liquidity, stale data, duplicate intent and emergency-stop state.
2. **No execution permission boundary is integrated.** Research candidates and forecasts must remain advisory. A future demo executor must require a signed/immutable authorization decision from the independent governor; missing, stale, malformed or unavailable inputs must deny.
3. **No end-to-end account/order attribution.** There is no durable mapping from account and order/fill to exact strategy/rule/model version, data snapshot and market events.
4. **No verified Binance Futures adapter.** MT5 is read-only; MT4 intentionally fails closed. No exchange account/order integration exists here.

### P1 — data and portfolio foundations
1. **Partially closed:** versioned SQLite migrations now persist normalized OHLCV bars with UTC event/receipt times, source ID, content digest and idempotent conflict handling. Still absent: source connector ingestion, late/gap quarantine, retention, backup/restore drills and a production database service.
2. **Partially closed:** append-only SQLite research events now connect to immutable graph nodes and typed directed edges with basic neighbor traversal. The graph currently links decoded source artifacts and data snapshots to research events, with directed neighbor traversal. The full strategy/model/account/fill attribution ontology, advanced graph query layer and HCIDM integration remain absent.
3. Portfolio aggregation is absent: multi-instrument positions, cross-margin, contract multipliers, inverse contracts, funding, swaps, fees, FX conversion and venue-specific margin rules are not modelled.
4. Risk stress testing is currently a simple explicit weighted long-only return shock. Correlation, volatility regime, gaps, spread widening, slippage, market impact, funding, margin and liquidation cascades are not included.
5. Forecast validation is not yet production-grade: no purged/embargoed walk-forward framework, calibration curves, Brier/log scores, confidence intervals, regime segmentation, drift alarms or challenger governance.
6. Historical replay is not a full event-driven execution simulator with bid/ask, partial fills, latency, rejected orders, queue position and realistic fees/funding.

### P2 — strategy and research integrity
1. IRL/ERL, CISD and other structure logic remain documented mechanical proxies; higher-timeframe context, full CHoCH state, order-block provenance and session/killzone calendars are incomplete.
2. Pair scanning currently uses full-sample hedge-ratio diagnostics; its own documentation correctly prohibits using that estimate as a causal/live parameter. A rolling, strictly past-only estimator and formal cointegration inference remain necessary.
3. Market-theory catalogue entries that require participant labels, order-book depth, options chains or factor data are not operational models until those inputs are sourced and validated.
4. Multiple testing, false-discovery control, Deflated Sharpe Ratio and Probability of Backtest Overfitting are not yet integrated into a strategy research registry.
5. No independent reference-data fixtures or third-party numerical cross-checks are supplied for every risk statistic.

### P3 — security, operations and release engineering
1. No deployed API/UI/database/tenant model exists in this repository; therefore tenant isolation, API authorization, rate limiting, secrets rotation, audit retention and service hardening cannot yet be certified.
2. CI currently runs one Python version on Ubuntu. Add supported-version/platform coverage, test coverage reporting, static typing/lint, dependency and secret scanning, SBOM, pinned/hash-locked release dependencies and artifact provenance.
3. The root repository tree does not currently include a LICENSE file. Confirm intended open-source licensing before public distribution.
4. Add structured, redacted audit logs, health/readiness checks, metrics, alerting, backup/restore drills and documented rollback before any deployment.
5. No real licensed historical dataset, broker contract test environment or independent security review is present.

## Required implementation sequence

1. **Close current risk analytics validation:** CI green on the latest exact commit; reference fixtures; explicit metric conventions; edge-case tests.
2. **Canonical data layer:** versioned schema/migrations, append-only raw observations, normalized bars, source provenance, event/receipt times, idempotency and data-quality quarantine.
3. **Unified event and attribution graph:** immutable market events, strategy/model/rule versions, setup evidence, account/order/fill attribution contracts; no order API in research services.
4. **Independent portfolio risk governor:** pure decision function, fail-closed state machine, hard limits, account/venue-specific contract math, stress/margin/liquidation checks, deterministic audit reason codes and comprehensive property tests.
5. **Adapter contracts and read-only integrations:** MT5 and Binance market/account data adapters with explicit units, timestamps, rate limits, reconnect handling and secret isolation. Keep MT4 unavailable until its bridge is independently reviewed.
6. **Event-driven paper simulator:** bid/ask, costs, funding/swaps, latency, partial fills, rejections, gaps, market impact and deterministic replay.
7. **Research/model governance:** purged walk-forward evaluation, untouched holdout, calibration, confidence intervals, regime/drift monitoring, multiple-testing correction and independent baseline comparison.
8. **Security and operations gate:** threat model, dependency/supply-chain scans, secret handling, authorization tests, backups, monitoring, rollback and external review.
9. **Demo-only release gate:** explicit user approval, isolated demo credentials, governor-enforced limits and kill switch. Live execution remains disabled unless separately and explicitly authorized.

## Non-negotiable invariants

- Preserve the existing ICT/SMC baseline and version it; new strategies remain independent modules.
- HCIDM remains the reasoning authority over the unified market-event graph.
- The independent hard risk governor is the sole execution-authorization authority.
- No analytics, forecast, LLM, strategy or connector may bypass or modify governor limits.
- Unknown, stale, conflicting or missing risk/data inputs fail closed.
- Research and data ingestion must not submit, modify or cancel orders.
- No live orders, live credentials or live-trading enablement during this implementation.
- A passing unit test or backtest is not proof of profitability, robustness or production readiness.

## Completion criteria

A gap is closed only when its implementation, tests, documentation, CI evidence and integration status are all recorded. A design note, interface stub or catalogue entry alone does not close an implementation gap.
