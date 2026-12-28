# ICT-SMC Quant Trader

Research-first ICT/SMC market scanning and forecasting primitives, with
read-only MetaTrader broker handshake foundations.

## Intraday and day trading in paper simulation

Use the existing Python runtime with a simulation ReservationBook and a closed M15 feed.

```python
from ict_smc_quant.unified_runtime import UnifiedRuntime

def make_paper_runtime(book, symbol, venue, currency, spread_cap, fee, calendar):
    return UnifiedRuntime(
        book, symbol, venue, quote_currency=currency, account_currency=currency,
        max_spread=spread_cap, round_trip_cost=fee,
        trading_mode="day_trading", session="london", session_closes=calendar,
    )
```

Pass the same positive integer `horizon_bars` to `cycle` and the forecast scope.
The default is one M15 bar. Use 1–4 for `intraday` or 1–96 for `day_trading`.
Time runs from the signal bar close. The earlier of the horizon and five minutes
before session close determines the planned exit. A session can shorten a forecast's
holding period. Review `trace["exit_at"]` for the actual deadline. Omitting the mode
and session keeps baseline behaviour.

- `london` runs 08:00–17:00 London time on weekdays.
- `ny_equities` runs 09:30–16:00 New York time on weekdays.
- `crypto_utc` runs midnight to midnight UTC every day.

These are simulation windows. Supply a mapping of exchange-local dates to aware
early-close datetimes or None for holidays. Unlisted dates follow the weekly schedule.
Only signals whose last bar opens in session qualify. Entries stop 20 minutes before
close, and one pending or open order is allowed per timed runtime.
Keep feeding `on_quote` even after the cutoff. Stops and targets take priority.
A missing quote can delay settlement overnight. The first later quote is flagged
`late_quote` and no fill is backdated. No broker orders are sent.

Run `python -m pytest -q tests/test_unified_runtime.py` with test dependencies installed.

## Current modules
- [Paper decision review](docs/PAPER_DECISION_REVIEW.md) covers scoped numeric forecasts,
  comparable settled cases, evidence-based explanations and offline M15 evaluation.
- Research pipeline flow and contracts: `docs/RESEARCH_PIPELINE.md`.
- Evidence-based institutional readiness audit: `docs/INSTITUTIONAL_READINESS_AUDIT.md` (research prototype; not approved for demo/live execution).
- Immutable market, forecast and setup contracts.
- Cohesive research pipeline: market-data quality gate, deterministic scanner and forecast orchestration, source digests and immutable research events.
- Canonical SQLite persistence: versioned migrations, idempotent OHLCV storage, immutable research-event ledger and content-conflict detection (`docs/CANONICAL_DATA_STORE.md`).
- Naive random-walk and historical-mean forecast baselines.
- Deterministic ICT/SMC scanner: IRL/ERL sweeps, FVG, BOS and CISD proxy.
- Candle Range Theory (CRT) and Opening Range Breakout (ORB) setup scanners.
- Broker-name matching, terminal discovery and MT5 read-only handshake adapter.
  MT4 demo bridge source is available; real terminal validation remains outstanding.
- Validated one-minute Bid-only OHLC CSV/CSV.GZ ingestion with UTC millisecond conversion, OHLC checks, duplicate/order rejection, gap reporting and SHA-256 provenance (`docs/M1_BID_OHLC_INGESTION.md`).
- Permanent dataset serials (`DS-YYYYMMDD-NNNNNN`), transactional catalog, immutable manifests/receipts, partitioned Parquet output with file hashes, independent tick-stream cross-validation and dataset-to-research lineage (`docs/DATASET_IDENTITY_PARQUET_AND_RECEIPTS.md`).
- Streaming Dukascopy BI5 and Bid/Ask CSV/CSV.GZ parsers with UTC checks,
  instrument-specific price scaling, source-file SHA-256 provenance and
  malformed/out-of-order quote rejection (`docs/BID_ASK_TICK_PARSER.md`).

## Broker connection security
Never paste broker passwords into ChatGPT, GitHub or source code. The planned
application uses an OS keychain/encrypted vault and stores only a credential
reference. Select the exact server shown in the terminal. Broker-brand matching
does not guess server names. Current code does not submit or modify orders.

For MT5 on the Windows machine running the terminal, install the optional
dependency with: python -m pip install -e ".[mt5]". Then install the package
and run the interactive pairing prompt with: python -m pip install -e . and
ict-smc-broker connect. Password entry is hidden and saved in the OS keychain.
Do not put passwords in command-line arguments.

The CLI accepts typed broker names, shows matching brand suggestions, and
requires the exact server name from the terminal. It does not invent server
names. MT4 requires a separately developed and security-reviewed local
read-only EA bridge; the current adapter intentionally fails closed.

## Agent orchestration and MT5 MCP
- LangChain + LangGraph are optional orchestration dependencies; deterministic research and risk controls remain authoritative.
- MT5 MCP integration is read-only by default and requires an explicitly configured MCP endpoint plus an explicit allowlist of read-only tool names. Order placement, modification, closing and other state-changing tools are denied.
- The connector does not enable trading and does not bypass the independent risk governor. See `docs/LANGCHAIN_LANGGRAPH_MT5_MCP.md`.

## Market-data source policy
- See `config/data_sources_manifest.json` for broker-parity MT5 ticks/bars, Dukascopy historical Bid/Ask ticks, FRED point-in-time macro series and optional structured economic-calendar API configuration.
- No retail website scraping is used as a market-data source.

## Neural-network ecosystem
The modular neural architecture catalogue and model-link registry are documented in `docs/NEURAL_NETWORK_ECOSYSTEM.md`. The catalogue contains 125 requested architecture names, canonicalized to avoid duplicate registry entries across feed-forward, recurrent, convolutional, transformer, graph, language, generative, reinforcement-learning and ensemble families. These are registered architecture options, not trained models; no model is promoted without provenance and validation.

## Project execution plan
See `docs/PRODUCTION_READINESS_ROADMAP.md` for the tracked completion checklist, neural-network roadmap, release gates and safety invariants. Completed items are retained as checked records; tasks are checked only after tests, docs, integration and exact-head CI are verified.

## Tests
Run python -m pip install -e ., then python -m compileall -q src tests,
python -m pytest -q and python -m pip check.

The research pipeline is advisory and research-only; it does not authorize or place orders. All scanner outputs are research candidates. Evidence scores are not calibrated
win probabilities. No demo or live trading is enabled by these modules.

## Graphical local broker manager (demo/read-only)
On the Windows machine with MetaTrader installed:

```bash
python -m pip install -e ".[mt5]"
ict-smc-broker-manager
```

Open `http://127.0.0.1:8765`. MT5 demo pairing and the MT4 read-only demo EA bridge are supported as an integration scaffold. The MT4 EA source is in `mt4/ICTSMC_ReadOnlyBridge.mq4`; compile it in MetaEditor, allow WebRequest to the loopback manager URL, generate a pairing token in the UI and paste it into the EA inputs. Never expose the manager port outside loopback.

The manager has no trade placement/modification/close endpoints. CI tests do not replace terminal-specific demo integration tests. Broker company/server detection is automatic from terminal metadata, but legal entity, regulator and current terms remain unverified until primary documents and the exact account jurisdiction are researched. See `docs/GRAPHICAL_BROKER_MANAGER_MT4_BRIDGE.md`.


## Controlled self-reengineering
The system can evaluate isolated challenger configurations through an evidence-gated improvement lifecycle. It cannot rewrite its own source code, replace the protected ICT/SMC baseline, alter risk settings or enable trading. Candidate promotion requires out-of-sample evidence, chronological walk-forward validation, realistic costs, robustness/risk checks and explicit human approval.

See [docs/SELF_REENGINEERING.md](docs/SELF_REENGINEERING.md) for the complete lifecycle, metrics, gates and rollback process. The first implementation is available as `SelfReengineeringPipeline` in `ict_smc_quant.self_improvement`.


## Broker and operational telemetry
The broker manager persists demo-account snapshots, heartbeat/latency events and MT5 closing-deal observations into a local SQLite WAL database. MT5 deal ingestion is idempotent; incomplete cost coverage and unknown strategy attribution are explicitly flagged. MT4 heartbeat telemetry is persisted, while MT4 closed-trade history awaits broker-timezone normalization. See [docs/TELEMETRY_INTEGRATION.md](docs/TELEMETRY_INTEGRATION.md).

Set `ICTSMC_TELEMETRY_DB` to override the default local database path. View persisted counts at `http://127.0.0.1:8765/api/telemetry/summary`. Account-scoped performance is available from `/api/telemetry/performance?account_id=...&starting_equity=...`. Metrics never combine accounts or currencies. No telemetry is uploaded to a cloud service.

The self-reengineering controller exposes `observe_telemetry(...)` to capture persisted account-/strategy-scoped outcomes and flag measured deterioration or data-quality gaps for investigation. These observations do not bypass walk-forward, stress-test or human-approval gates.
