# Stage 3 conditional drawdown and path stress

Previously examined bundled actual Binance BTCUSDT M15 data (11,136 bars,
1,076 matched protected-scanner exit episodes in six fixed chronological
evaluation folds), this reuses the exact existing unit-notional signed log
return replay, no tuning, no actual account or execution. Costs 6/12bps
round trip; funding and real bid/ask not included. These are closure-mark
proxy returns, not actual risk-governed equity. The independent bootstrap
script records input hashes, code SHA, seeds and results.

CDaR at 95% is the mean of the worst 5% of empirical **time-point** fractional
drawdowns, with exact fractional weighting; distinct from expected
shortfall of returns or tail maximum drawdowns across paths. Stress uses
10,000 trade permutations without replacement per cost and 10,000
non-wrapping five-trade moving-block bootstraps per cost, preserving local
within-block serial ordering. Each path uses original trade count and
compounded net proxy. Seed 17/2654435752; nearest-rank quantiles.
Not a probability guarantee or optimization/sizing authority.

| Cost | Observed max DD | CDaR 95% | Permutation p99 DD | Block p99 DD |
|---|---:|---:|---:|---:|
| 6 bps | 53.65% | 52.06% | 59.14% | 70.10% |
| 12 bps | 75.54% | 74.34% | 77.30% | 84.08% |

40,000 total stressed paths. Serial-block resampling exposes materially
worse tail paths than independent scrambling. Existing strategy remains
unqualified; no sizing or parameters changed, no martingale, no promotion.
Reproduce with `python -m scripts.drawdown_stress_replay` in the checkout;
the result file is an offline diagnostic, not an independently unseen
holdout or actual forward demo.
