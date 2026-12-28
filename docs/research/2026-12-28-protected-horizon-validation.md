# Milestone seven — cost-aware protected intraday/swing challenger

**Evaluation performed; profitability gate NOT passed.** The six previous
engineering work packages are implemented and required CI is green at
9115e45310cebab5415a0f73cb14076f2558218f. This work addresses the net-edge
problem rather than weakening the scanner, risk governor or SL requirement.

## Frozen protocol and data

Before reading outcome data, locked the protocol file SHA256
2e0fa0c55eb588e39663618aa9575f4fcbcf62fd1aecb89fdd83f317535ba1de.
Downloaded and verified 72 monthly Binance public USD-M perpetual archives
(36 H1 kline files plus 36 actual funding-rate files) for BTC, ETH and XRP,
Jan-Dec 2023. 26,280 contiguous H1 bars and 3,285 funding events. Four
predeclared strategies across H1/H4, 24 cells, two independent development
halves; 200-bar warmup each. H4 assembled from four contiguous H1 bars.
Trend scanner uses existing ICT/SMC signals only when their nonconflicting
direction matches the EMA50/200 trend (close above/below both in order).
Keltner and Donchian55 controls use same trend alignment. Stop distance
1.5 ATR14, target 2R, max hold H1 8h or H4 48h with protection; entry at
second-next signal bar open. Hourly bars resolve protective exits with stop
first when ambiguous, adverse open for gap stop, limit-capped target. No
overlap per candidate. No intrabar lookahead for entries. Historical
availability assumed close + 1s, not actual receipt.

All-in illustrative cost scenarios 6, 12, 20 bps **plus** actual archived
absolute funding rates multiplied by entry-notional proxy. Ignore funding
credits; charge through exit-hour close, not a broker invoice. Fixed
nominal stop risk at most 0.5% of hypothetical equity and exposure <=1x;
no martingale. Costs/gaps can exceed nominal risk. The shared closed-replay
metrics report compounded closed trade proxy NAV, not actual NAV or sizing
authorization. Separate symbols are not a simultaneous portfolio.

Selection at 20bps requires at least 25 trades per half, positive mean log
return and PF>1 in both, pooled PF>=1.15, Sharpe>=0.5, closed trade DD<=8%.
Best minimum half-mean; at most one identity per asset. Selected BTC H4
trend-aligned scanner only. No ETH or XRP candidate and their held-out
archives were deliberately not fetched. The discovery JSON was written and
hashed before any selected holdout file was fetched:
3bc015c03687d782195c7f80f8fd4ba3dfdd6ac54207cecfb0d590f99fb186e5.

## Development — material improvement, but no promotion

2023, 20bps + funding stress:

| BTC H4 | Trades | Net proxy | Win % | PF | Sharpe | Sortino | Calmar | Closed DD |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Unfiltered scanner | 207 | -3.67% | 41.1 | 0.941 | -0.371 | -0.607 | -0.609 | 6.22% |
| Trend-aligned scanner | 117 | +11.52% | 49.6 | 1.398 | 1.442 | 2.801 | 3.219 | 3.58% |

Selected development halves: +3.25% (53 trades, PF 1.267) and +8.00%
(64 trades, PF 1.502). Improved trade frequency, payoff and risk-adjusted
metrics on development do not establish generalization.

## Locked historical evaluation

Downloaded only the BTC H1 and funding archives for July-Dec 2024 after the
selection was locked, 12 files with official SHA-256 checksum verification.
4,416 H1 bars and 552 funding events, independent historical period disjoint
from prior 2025/2026 session matrix and March 2024 quote tests. This is
retrospective replication, not a claim that all past human research has never
seen this market period. 58 completed episodes, zero ambiguous hourly exits
or gap stops. No re-selection or threshold changes.

| All-in bps + funding stress | Net risk-capped proxy | Win % | PF | Sharpe | Sortino | Calmar | Closed DD | Raw Kelly |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 6 | -1.13% | 41.4 | 0.932 | -0.305 | -0.471 | -0.345 | 6.47% | -3.04% |
| 12 | -2.01% | 41.4 | 0.878 | -0.567 | -0.849 | -0.587 | 6.72% | -5.77% |
| 20 | -3.16% | 41.4 | 0.811 | -0.915 | -1.317 | -0.874 | 7.06% | -9.64% |

Four-week circular block bootstrap, 2,000 samples seed 17, lower 0.05/3
quantile average weekly log return -0.005131 (approximately -51.31 bps).
Selected BTC candidate failed mean, PF, Sharpe and conservative lower bound;
risk cap did limit closed drawdown. Capped Kelly is zero in all three
evaluation cost stresses. No deployable candidate. The economic problem is
not solved simply by longer holding periods or trend alignment. Preserve
risk controls and protected v1 scanner; test next hypotheses only on new
development periods, with explicit abstention and frozen independent
evaluation. The user requires real MT5 demo and profitable forward performance.

## Software and reproducibility

New replay logic leverages existing scanner, channel signals and shared
risk analytics; selection cannot use holdout. Focused tests cover temporal
causality, H4 aggregation, stop-first ambiguity, adverse gap stop,
development-only selection and block-bound gate. Full regression: 558
tests, compile, dependency check. Exact-head CI still pending.

Source: [Binance data archive documentation](https://github.com/binance/binance-public-data).
Exact URL/checksum for each candle and funding file in JSON companions.
Download according to companion manifests, run development stage and verify
the frozen SHA before downloading or running the selected holdout:
`python scripts/protected_horizon_validation.py develop ARCHIVES DISCOVERY.json`,
then `python scripts/protected_horizon_validation.py evaluate ARCHIVES EVAL.json
--discovery DISCOVERY.json --sha256 DISCOVERY_SHA`.
No real fills, account-specific commissions/funding, order/queue execution
or capital deployment. No orders placed, no model promotion.
