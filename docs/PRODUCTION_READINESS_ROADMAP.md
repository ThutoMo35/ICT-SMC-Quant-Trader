# ICT-SMC Brain v3.0 — Production Readiness Roadmap

**Historical foundation tracking branch:** `feat/institutional-risk-validation`; current draft integration branch `research/cross-provider-risk-metrics`.
**Current status:** adaptive trading and financial intelligence system under staged commissioning; not approved for broker demo order routing or live execution. See [deployment acceptance matrix](DEPLOYMENT_ACCEPTANCE_MATRIX.md) for current gates and advancement evidence.
**Continuous development:** see the [D0–D6 milestone and continuous validation ledger](CONTINUOUS_DEVELOPMENT_MILESTONES.md). Final deployment remains on hold.

**Operating rule:** keep this checklist current. A task is complete only when code, tests, documentation, CI evidence and integration status agree. A design note or placeholder does not count as implementation.

## Neural-network ecosystem: verified baseline

The original foundation had no dedicated neural-network model implementation. Since then, historical MLP/backpropagation and logistic challenger evaluation have been integrated in the research subsystem; model promotion and broker execution remain unverified. The statistical baselines remain operational.

BERT, LSTM, KNN, DQN and QNN have appeared in earlier project architecture discussions, but none is verified as an operational model in the current repository. Do not label them implemented until code, tests and model artefacts exist.

## Completed foundations — retain as completed, subject to current CI repair

- [x] Immutable market-bar, forecast and setup contracts.
- [x] Deterministic ICT/SMC scanner foundation (IRL/ERL proxies, FVG, BOS and CISD displacement proxy).
- [x] CRT and ORB deterministic scanner primitives.
- [x] Naive random-walk and historical-mean forecast baselines.
- [x] EWMA volatility and empirical quantile calculations.
- [x] Research pipeline joins input quality validation, baseline forecasts, scanner results and immutable research events.
- [x] Versioned SQLite canonical store and append-only research-event ledger.
- [x] Typed immutable graph nodes and edges with basic neighbor traversal.
- [x] Bounded multi-format file decoding and source/artifact provenance links.
- [x] Research-only market-theory and CCDC diagnostic modules.
- [x] Historical risk analytics: VaR/ES, risk-adjusted metrics, coverage diagnostics, capped fractional-Kelly diagnostic and explicit weighted stress shocks.
- [x] Institutional-readiness audit documents known release blockers and safety invariants.
- [x] No broker order-submission or live-trading API introduced by these research additions.

## Current repair gate

- [x] Fix malformed import line in `tests/test_ingestion.py` (literal escaped newline caused Python compile failure); exact-head CI verification remains pending.
- [ ] Run compile check, full pytest suite and dependency consistency check on the exact latest branch head.
- [ ] Record exact commit SHA, workflow run URL, test count and conclusion here.
- [ ] Inspect and repair any further failures before adding another major subsystem.

## P0 — safety and execution authorization (release blockers)

- [ ] Specify and implement independent hard risk governor as a pure, deterministic, fail-closed decision service.
- [ ] Define immutable risk input snapshot: equity, balance, open positions, orders, daily PnL, drawdown, leverage, margin, liquidation distance, liquidity, data freshness and kill-switch state.
- [ ] Implement venue/contract-aware exposure math: linear and inverse contracts, multipliers, quote/base currencies, FX, fees, funding and swaps.
- [ ] Enforce hard caps for per-trade risk, daily loss, drawdown, gross/net exposure, concentration, leverage and margin headroom.
- [ ] Reject missing, stale, conflicting, malformed or non-finite risk inputs.
- [ ] Add duplicate-intent/idempotency controls and deterministic denial reason codes.
- [ ] Prove no strategy, forecast, LLM or adapter can authorize execution or modify governor limits.
- [ ] Add property-based, boundary, fault-injection and fail-closed tests.
- [ ] Keep all execution disabled; no live orders or live credentials during development.

## P1 — canonical data and event attribution

- [ ] Add market-data connector ingestion contracts with source identity, event time, receipt time, sequence and content digest.
- [ ] Add late, duplicate, missing, out-of-order and corrupt-data quarantine/reconciliation.
- [ ] Add retention policy, backup/restore and migration rollback tests.
- [ ] Expand graph ontology: instruments, venues, market events, structure observations, setups, strategy versions, feature versions, model versions, forecasts, risk decisions, accounts, orders and fills.
- [ ] Add stable typed relationship contracts and query APIs without allowing graph contents to authorize orders.
- [ ] Integrate HCIDM as reasoning authority over the unified graph; preserve provenance and explainable evidence paths.
- [ ] Add end-to-end attribution contracts linking each simulated account/order/fill to exact strategy, feature, model, data snapshot and market-event versions.
- [ ] Add multi-instrument portfolio aggregation and venue-specific margin/funding/fee calculations.

## P1 — forecasting and neural-network programme

### Stage A: model contracts and statistical baselines
- [ ] Define versioned model interface: input schema, feature version, training window, forecast horizon, output distribution, uncertainty, provenance and model digest.
- [ ] Build model registry with immutable versions, dataset fingerprints, training configuration, metrics and approval status.
- [ ] Add naive, historical-mean, linear/logistic and regularized regression challengers.
- [ ] Establish causal feature generation; enforce no look-ahead, no future leakage and point-in-time availability.
- [ ] Add purged/embargoed walk-forward splits and untouched final holdout.
- [ ] Evaluate MAE/RMSE for point forecasts; directional metrics only as secondary diagnostics; Brier/log loss and calibration for probabilistic outputs.
- [ ] Report confidence intervals, regime segmentation, turnover/cost sensitivity and model stability.

### Stage B: first neural models
- [x] Add expanded 125-name canonical neural architecture catalogue (equivalent names deduplicated) covering feed-forward, recurrent, convolutional, attention, graph, language, generative, unsupervised, reinforcement-learning, ensemble and experimental families. This is a catalogue/contract, not numerical model implementations.
- [x] Add immutable model-card lifecycle stages and provenance requirements for trained-or-later entries.
- [x] Add typed directed model-to-model relationship registry and stable architecture-catalogue digest (in-memory only).
- [ ] Persist model registry and synchronize model nodes/links into canonical event graph.
- [ ] Implement MLP as first nonlinear benchmark on versioned engineered features.
- [ ] Implement GRU and LSTM sequence models as separate challengers.
- [ ] Implement causal TCN and benchmark against GRU/LSTM.
- [ ] Require deterministic seeds, reproducible training, checkpoint provenance and CPU-capable tests.
- [ ] Compare every model with statistical and non-neural baselines; reject models that do not demonstrate robust out-of-sample incremental value.

### Stage C: graph and specialist models
- [ ] Expand event graph with strategy/model/setup/instrument relationships before GNN training.
- [ ] Implement GNN only after graph labels, temporal cutoffs and leakage-safe graph snapshots are defined.
- [ ] Add autoencoder anomaly detector as an advisory market-data/regime diagnostic.
- [ ] Add transformer time-series challenger only if longer context provides measurable benefit.
- [ ] Add regime classifier and mixture-of-experts gating only after regime labels and stability tests exist.
- [ ] Add BERT/news sentiment only with lawful timestamped text data and source provenance.
- [ ] Keep CNN/order-book models conditional on reliable depth snapshots and realistic venue data.

### Stage D: model governance
- [ ] Add champion/challenger promotion policy, approval records and rollback.
- [ ] Add drift monitoring for features, residuals, calibration and regime distribution.
- [ ] Add model kill switch and automatic fallback to approved baseline.
- [ ] Ensure models output forecasts/evidence only; none can bypass the hard risk governor.
- [ ] Defer DQN/PPO/SAC until the paper simulator is credible; train only in isolated simulation.
- [ ] Defer QNN/quantum models until there is a concrete benchmark and reproducible advantage over classical models.

## P1 — adapters and simulation

- [ ] Implement Binance Futures market-data adapter with explicit symbol mapping, timestamps, rate limits, reconnects and data validation.
- [ ] Expand MT5 read-only integration with contract tests and explicit account/terminal identity.
- [ ] Keep MT4 unavailable until a separately reviewed local bridge exists.
- [ ] Implement event-driven paper simulator: bid/ask, spread, fees, funding/swaps, latency, partial fills, rejections, gaps, queue position and market impact.
- [ ] Replay identical event streams deterministically and compare expected vs simulated fills.
- [ ] Test fast scalping and intraday modes independently; do not tune only on one timeframe or instrument.

## P2 — research integrity and strategy validation

- [ ] Complete higher-timeframe structure context, CHoCH state and order-block provenance without replacing the protected ICT/SMC baseline.
- [ ] Add strictly past-only rolling pair/hedge-ratio estimation and formal cointegration inference.
- [ ] Add multiple-testing controls, false-discovery rate, Deflated Sharpe and Probability of Backtest Overfitting.
- [ ] Add independent reference fixtures and numerical cross-checks for risk statistics.
- [ ] Validate robustness across instruments, venues, sessions, volatility regimes and realistic cost assumptions.
- [ ] Maintain independent strategy modules and immutable strategy versions.

## P3 — security, operations and release engineering

- [ ] Confirm and add the intended repository licence.
- [ ] Add supported Python-version CI matrix and platform coverage where relevant.
- [ ] Add lint, type checks, test coverage threshold, dependency vulnerability scans, secret scanning and SBOM generation.
- [ ] Pin release dependencies and produce build provenance/attestations.
- [ ] Add threat model, secrets isolation, least-privilege permissions and redacted audit logs.
- [ ] Add service health/readiness, metrics, alerting, backup/restore drills and rollback.
- [ ] Obtain independent security review and broker/API contract validation.
- [ ] Create isolated demo-only release gate with explicit user approval, governor enforcement and kill switch.
- [ ] Keep live trading disabled unless separately and explicitly authorized.

## Model architecture recommendation

Implementation order: **MLP → GRU/LSTM → TCN → GNN → transformer → regime-gated ensemble**. BERT belongs in a separate timestamped text-intelligence stream. Autoencoders are advisory anomaly detectors. CNNs require suitable order-book/depth or image-like inputs. Reinforcement learning is deferred until the event-driven simulator is credible. Quantum neural networks are research-only and not a production priority.

## Completion and scratch-off policy

A task may be changed to [x] only after:
1. The implementation exists on the tracked branch.
2. Tests exercise success, failure and boundary conditions.
3. Documentation states capabilities and limitations.
4. The exact branch-head CI passes.
5. Integration and safety boundaries are checked.

When a task is completed, record its commit SHA and CI run in the relevant section. Do not delete completed items; preserve them as the project history.
