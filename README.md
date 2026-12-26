# ICT-SMC Quant Trader

Research-first ICT/SMC market scanning and forecasting primitives, with
read-only MetaTrader broker handshake foundations.

## Current modules
- Research pipeline flow and contracts: `docs/RESEARCH_PIPELINE.md`.
- Evidence-based institutional readiness audit: `docs/INSTITUTIONAL_READINESS_AUDIT.md` (research prototype; not approved for demo/live execution).
- Immutable market, forecast and setup contracts.
- Cohesive research pipeline: market-data quality gate, deterministic scanner and forecast orchestration, source digests and immutable research events.
- Canonical SQLite persistence: versioned migrations, idempotent OHLCV storage, immutable research-event ledger and content-conflict detection (`docs/CANONICAL_DATA_STORE.md`).
- Naive random-walk and historical-mean forecast baselines.
- Deterministic ICT/SMC scanner: IRL/ERL sweeps, FVG, BOS and CISD proxy.
- Candle Range Theory (CRT) and Opening Range Breakout (ORB) setup scanners.
- Broker-name matching, terminal discovery and MT5 read-only handshake adapter.
  MT4 remains unavailable until its local EA bridge exists.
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
