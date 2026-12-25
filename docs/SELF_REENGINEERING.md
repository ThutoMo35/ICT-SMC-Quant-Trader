# Controlled system self-reengineering

## Objective
Continuously improve system quality using measured evidence, while preventing autonomous code changes, strategy replacement, risk-policy drift or unauthorized trading. The first implementation provides a deterministic, auditable challenger pipeline. It does not rewrite source files, retrain models, alter broker settings or place orders.

## Improvement cycle
1. **Observe** — collect market-data quality, feed freshness, terminal latency/jitter, setup outcomes, net P&L after costs, drawdown, execution quality, model calibration, incidents and software health.
2. **Detect** — identify drift, recurring defects, degraded expectancy, unstable latency, missing data, model calibration loss or operational failure. Tag each observation with time range, source and provenance.
3. **Diagnose** — separate market-regime change, data defect, strategy weakness, execution friction, broker restriction and software defect. Do not infer causation from correlation alone.
4. **Form a hypothesis** — state the measurable problem, proposed intervention, expected benefit, downside, affected component and falsification test.
5. **Create isolated challenger** — version the candidate and configuration hash. The first release allows one or two whitelisted non-risk parameters only. The protected ICT/SMC baseline remains unchanged.
6. **Shadow test** — run candidate beside the baseline without sending orders or influencing execution.
7. **Walk-forward validation** — chronological train/validation/test windows, purged/embargoed boundaries where labels overlap, untouched final holdout, realistic spread/commission/swap/funding/slippage, venue-specific volume semantics and no look-ahead.
8. **Robustness and adversarial tests** — regime segmentation, parameter sensitivity, bootstrap uncertainty, Monte Carlo sequence risk, latency/market-impact stress, missing/stale data, reconnect/failover, outlier and fault injection.
9. **Independent risk review** — verify every risk invariant and ensure candidate outputs cannot change position sizing, leverage, stop/kill-switch policy, risk limits, broker permissions or execution authority.
10. **Human approval** — named reviewer and immutable approval reference required.
11. **Promote as challenger** — versioned challenger becomes the research champion; it does not replace or mutate the protected baseline. Baseline-versus-challenger comparison continues.
12. **Monitor and rollback** — detect performance/calibration/latency drift and operational regressions. Deactivate the challenger and return to the previous approved challenger (or baseline) on a failed gate. Keep the audit trail.

## First-release gates
- One or two parameters per research round; allowed keys: `ema_fast_period`, `ema_slow_period`, `atr_period`, `minimum_evidence_score`, `target_r_multiple`.
- Risk, leverage, position sizing, baseline strategy, broker adapter, credentials, execution authority and live-trading settings are not tunable.
- Defaults: at least 100 out-of-sample trades, 5 chronological walk-forward folds, overfit gap <= 0.20, transaction costs included, no detected leakage, net expectancy better than baseline and maximum drawdown no worse than baseline.
- Risk invariants and slippage/cost stress must pass.
- No automatic promotion. Explicit approval identity and approval reference are mandatory.
- Candidate IDs are deterministic; stages and evidence references are appended to the audit log.
- Rollback deactivates the challenger; it never changes the baseline hash.

These numeric gates are conservative starting defaults for the pipeline, not universal statistical guarantees. They must be calibrated against instrument, timeframe, sample size and regime, and should be made stricter where evidence warrants.

## System-wide engineering improvements
Code, schema, model, dependency, broker integration and infrastructure changes follow a separate engineering path:
- create an issue with reproducible evidence and severity;
- branch from a known commit and preserve upstream licences/pinned versions;
- threat-model and review data migration, security and tenant impact;
- implement behind a disabled feature flag;
- add unit, contract, integration, replay, property/fuzz, regression and failure-mode tests;
- compare against the previous release and protected strategy baseline;
- require code review and CI before merge;
- stage on synthetic data, then demo/read-only integration;
- retain rollback instructions and migration compatibility.
The self-improvement agent may draft a patch or issue, but it cannot commit/merge/deploy code or modify risk controls autonomously.

## Metrics and audit record
Track net expectancy in R and currency; gross/net P&L; costs by commission, spread, slippage, swap and funding; win/loss distribution; profit factor; Sharpe/Sortino where sample permits; max drawdown; exposure and concentration; probability-of-ruin estimate with assumptions/interval; MAE/MFE; execution latency and jitter; fill/reject rates when fills exist; data freshness/completeness; model calibration and drift; software error/incident rates.

Every evaluation must retain dataset/version and time cutoffs, feature/model/config hashes, strategy version, baseline hash, code commit, venue/instrument/timeframe, cost model, random seeds, folds, metrics, uncertainty, failure reasons, reviewer and approval reference. Never label synthetic or backtest results as live performance.

## Safety boundary
This is research and demo/read-only infrastructure. There are no order APIs in this pipeline. The independent hard risk governor remains the sole authority for any future execution authorization. No self-learning component can weaken, override or bypass it. Live trading remains disabled and requires a separate explicit authorization and independent release gate.


## Measured telemetry feedback
The pipeline exposes `observe_telemetry(telemetry_store, account_id, starting_equity, actor, strategy_id)`. It reads account-/strategy-scoped persisted broker outcomes, records a timestamped observation and emits investigation flags such as missing closed-trade history, incomplete cost coverage, non-positive realized expectancy, broker connection degradation, expectancy deterioration and drawdown expansion.

These flags create research observations only. They do not change strategy parameters, create orders or satisfy walk-forward approval gates. A measured broker history is not automatically a valid out-of-sample experiment: challenger evaluation still requires separate chronological replay evidence, realistic costs, sample-size checks, robustness testing and human approval. This separation prevents in-sample/live observations from being misrepresented as independent validation.
