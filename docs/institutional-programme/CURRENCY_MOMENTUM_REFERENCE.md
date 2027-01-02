# R5 — Currency momentum and risk-matched control, development only

**Result: no strategy qualified.** Currency-level, not pair-name-level,
rank and directional hypotheses were frozen in
[the plan](../research/2026-12-31-currency-momentum-plan.md) before
the retrieval and before reviewing any results. The new offline
diagnostic uses canonical pair parsing in `currency.py`, actual
input price orientation, existing `risk_metrics.performance_metrics`,
drawdown CDaR diagnostics and dataset-catalog / attribution digests.
This is a matched swing/factor benchmark; it neither duplicates the
ICT/SMC scanner nor changes scalp-swing execution, trade permissions,
the independent risk governor or live sizing. No model promotion.

**Provenance.** FRED H.10 7 USD pairs: daily NYC noon indicative spot
references, not executable quotes or forwards. The [Federal Reserve
H.10 release](https://www.federalreserve.gov/releases/H10/) explains
weekly publication and the 2006–2009 publication interruption. The
graph download unexpectedly returned the entire 1971–2026 public
range; only the date column was inspected, the two predefined
development ranges scoped before numerical analysis, the overbroad
download discarded with its SHA recorded. 4,511 in-scope reference
dates, 4,342 all-seven complete, 169 missing; 30,394 complete
currency observations. No 2019+ reference prices used, no protected
forward or lockbox file accessed. Actual retrieval 09:06:09 UTC
31 Dec 2026, scoped file SHA
`44da9e0922b8c2440cf080d08faaaefac4652f3cd23a71eaf7c59d10033cccaa`.
Real-time publication vintages remain unverified; 10-day lag is
conservative routine release assumption, not point-in-time proof.

**Controls and costs.** 183 frozen monthly opportunities, 182 eligible,
one excluded crossing the publication-history split; 16 calendar-year
blocks. USD per foreign currency orientation, balanced net initial USD
leg (maximum absolute residual 6.94e-17) and gross <=1. Each active
arm on an episode is scaled down to lowest trailing sample risk;
maximum matched daily vol discrepancy 1.73e-18. No upscaling or
recovery sizing. Abstaining arms retain the opportunity with zero
exposure/cost, not a fictitious winning trade; comparisons to an
always-active fixed basket mix timing, exposure and direction. Reverse
hybrid has identical active periods, estimated risk and costs and
opposite weights, a stronger directional falsification. Two predeclared
cost scenarios: 12/24 bps round trip and adverse 1/2 bps per calendar
day financing proxy, scaled by gross exposure; no measured broker
spread, carry or contract-specific execution. Those are intentionally
hypothetical sensitivity tests.

| Frozen arm | Active / 182 | Base mean bps/episode | Stress mean bps/episode | Base PF | Stress PF | Base compounded reference return | Stress compounded reference return |
|---|---:|---:|---:|---:|---:|---:|---:|
| Fixed balanced | 182 | -39.86 | -78.72 | .304 | .093 | -52.02% | -76.45% |
| Fast rank | 182 | -40.33 | -70.46 | .244 | .076 | -52.34% | -72.54% |
| Slow rank | 182 | -29.83 | -60.17 | .370 | .129 | -42.29% | -66.86% |
| Hybrid ranks | 98 | -17.33 | -34.02 | .359 | .134 | -27.33% | -46.46% |
| Neutral time series | 111 | -19.86 | -41.60 | .322 | .107 | -30.63% | -53.39% |
| Reverse hybrid | 98 | -16.07 | -32.77 | .398 | .160 | -25.65% | -45.22% |

These are reference-proxy episodes, not executed trades, not account
returns. Gross scaling/abstentions reduce absolute risk and cost;
outperformance of a losing comparator is not an edge. Hybrid loses
to the identically matched reverse hybrid by 1.25 bps/eligible episode
at both frictions; familywise nominal 95% lower bound -20.82 bps.
All six have negative mean and compounded return, both frictions.
The 5,000 shared calendar-year block max-centered bootstrap across
all 12 contrasts is descriptive, not independent qualification.
Raw closed-episode drawdown/CDaR, win fractions, profit-factor states,
cost attribution and all contrasts are available in the result receipt.
No annualized Sharpe/Sortino/Calmar inference on irregular reference
episodes spanning a hiatus, no true account PnL or Kelly sizing.

**Evidence.** Full local receipt SHA
`4d563619a37a403158280867cc30a5a280a414ecb830a965e1d72dd4cf1c09e2`;
exact report file SHA
`01a010a95878ff7f366134c385b5fd5544fe4b36034285157a4d7bffa11cb3cf`;
catalog receipt
`4bb81dd9e8f2343af6b08ba8a65ae3acf89f11fdba03993fe894d0d99212d6d8`.
The final implementation reproduced both the complete episode set and
summary exactly from scoped bytes, without altering a parameter or
re-registering a trial. [Summary JSON](../research/2026-12-31-currency-momentum-development.json).
Next independent qualification would need actual broker-venue bid/ask,
known costs/financing, actual forward observations and independently
preregistered controls. Keep all negative results; do not tune this
known sample or use this benchmark as an independent signal.
