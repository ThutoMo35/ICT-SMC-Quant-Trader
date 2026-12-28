# Consolidated Build ICT-SMC Brain requirements — 2026-12-28

Recovered conversation summaries, not a complete transcript or verified implementation inventory. Every item requires traceability to main, runtime wiring and tests. Earlier claims of implementation are not acceptance evidence.

## Protected invariants
Preserve original ICT/SMC baseline and frozen benchmarks. HCIDM reasons over shared market event graph; independent hard risk governor alone authorizes execution. Fail closed, demo/paper/read-only first, explicit live authorization, no martingale or automatic promotion. No duplicate engines. Reference repositories are references, not mandatory dependencies (APEX MIT UI explicitly approved).

## Consolidated acceptance register
| Area | Requirements | Evidence / remaining work |
|---|---|---|
| Strategy | CRT, ORB, AMD/PO3, H4 wick to M15 sweep/MSS/FVG, BOS/CHoCH/CISD, OTE, OB, breaker, IFVG, Unicorn, Silver Bullet, Turtle Soup, SMT, inducement, internal/external liquidity, supply/demand, POI, trendlines, gaps, Fibonacci, range/reversal/crash/jump logic | H4 consolidation reported shadow only; verify all on main, deduplicate PO3/AMD, test causal long/short paths |
| Indicators | EMA/SMA, VWAP/anchored, Supertrend, Ichimoku, Aroon, PSAR, DMI/ADX, RSI/Stoch RSI, MACD, CCI, MFI, OBV, ATR, Bollinger, Keltner, Donchian, CHOP, Heikin Ashi, Hull, T3, CMF, Williams R, TRIX, CMO, VPT, EOM, KAMA, Alligator, divergence, fractional derivatives | Verify shared versioned feature registry, no duplicate votes |
| Flow | footprint, volume profile, POC/VAH/VAL, delta/CVD, absorption, order book, liquidity pools, bubbles | Require actual trade-side data; tick volume not exchange volume |
| Intelligence | HCIDM, 20 sequence primitives, causal/Bayesian inference, cross-strategy induction/deduction, counterfactuals, model voting, uncertainty, regime/Markov, memory, drift, calibration, attribution, event graph, controlled self-improvement | PR7 reported CI green; main integration and training unverified |
| Optimisation | Optuna, Nevergrad, Ray, constrained multiobjective/Pareto, robust optimisation, sensitivity, ablation, PCA, walk-forward, purged CV, Monte Carlo, overfit controls | Optional runtimes and optimisation specification reported; execution and independent holdout unverified |
| Execution | MT4/MT5/Binance Futures, broker type detection, scalping/intraday/swing research, TP/SL/TSL, BE, partials, gap fills, costs, session DST, risk limits | Real broker streaming and end-to-end paper lifecycle unverified |
| Data | historical and streaming canonical feeds, provenance, cross-source validation, deduplication, 550504 local MT5 candles, crypto history, GitHub/public APIs, quality and availability gates | Local data not accessible from chat; audit is not replay |
| Analytics | accounting, finance, statistics, quant finance, reliability, QA, economics, geopolitics, maths, advisory; portfolio diversity, heat, PnL, expectancy, PF, Sharpe/Sortino, drawdown, ruin, costs, latency | Domain tests and PR8/9 reported; verify runtime and UI |
| Interface | APEX MIT golden radial core, all 19 nodes clickable with real commands/results, charts, broker, portfolio, risk, execution, data, fundamentals, voting, backtest, optimisation, Monte Carlo, quant, health, storage, voice, credentials, updates, HCIDM, strategy | page.tsx placeholder confirmed in prior inspection; no lower duplicate buttons |
| Voice | dual voice, Faster-Whisper, Silero VAD, Kokoro, multilingual, consent-only cloning, human confirmation | Optional runtimes not verified |
| Security/release | secure vault, loopback auth, audit, dependency scans, hardware/storage detection, installer progress/cancel/finish, rollback, persistent paths, Windows/WebView2, CI | User log 380 tests passed and npm zero vulnerabilities; Python audit and complete installed application verification outstanding |
| Validation | real and synthetic labelled separately, cost-aware event-driven backtest, 1/10-year and available inception histories, paper forward, profitability and reliability profiling, no unsupported performance claims | Earlier BTC benchmark negative after costs; PR30 challenger requires independent holdout |

## Definition of done
For each requirement record source, code path, main commit, API/runtime entry point, UI command where relevant, regression test, observed result and remaining limitation. Resolve existing defects and integrations before expanding scope. Never equate a specification, draft PR, synthetic smoke test or successful build with production readiness.
