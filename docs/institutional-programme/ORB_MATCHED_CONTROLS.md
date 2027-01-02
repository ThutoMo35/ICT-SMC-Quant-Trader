# R2 / F44 — opening-range matched-control validation

The existing ORB scanner and existing bid/ask fixed-protection replay
are now reused by a single research consumer with a frozen control
family, common quote-eligible days, causal candle-close timing,
observed-spread base cost and doubled-spread stress. No new trading
strategy or risk gate. [Frozen plan](../research/2026-12-31-orb-matched-control-plan.md);
[computed results](../research/2026-12-31-orb-matched-control-results.json).
Four prior-viewed clock-reviewed HistData archives; final holdout and
prospective observation cohorts untouched.

## Development results

Net bps per matched eligible session, including zero for an abstention
(not as a trade). Each asset has 46 planned weekdays.

| Asset / arm | Trades | Matched days | Base bps/session | Stress bps/session |
|---|---:|---:|---:|---:|
| EURUSD 08:00 ORB | 26 | 30 | -0.209 | -2.074 |
| EURUSD 07:00 placebo | 27 | 30 | -4.760 | -6.893 |
| EURUSD 09:00 placebo | 20 | 30 | -1.155 | -2.615 |
| EURUSD volatility placebo | 29 | 30 | -2.523 | -4.632 |
| XAUUSD 08:00 ORB | 31 | 45 | -1.736 | -4.560 |
| XAUUSD 07:00 placebo | 32 | 45 | -2.877 | -5.737 |
| XAUUSD 09:00 placebo | 34 | 45 | -1.640 | -4.435 |
| XAUUSD volatility placebo | 38 | 45 | -2.623 | -6.056 |

Both 08:00 hypotheses have negative net expectancy. EURUSD outperforms
the time and volatility controls descriptively, but its own net return
is negative; XAUUSD's 09:00 control is slightly less negative. Neither
is a qualifying profitable strategy. EURUSD had 16 incomplete weekdays
(15 quote gaps and one missing common quote window); XAUUSD one missing
window. No arm-specific exclusion. Nine and ten observed calendar-week
blocks, respectively; below predeclared 20-week/100-session minimum,
therefore both **inconclusive**, not statistically certified rejection
or a promotion. Base ORB PF 0.937 / 0.541 EURUSD / gold. Approximate
80%-power MDEs for the ORB-vs-zero contrast 4.03 / 4.70 bps/session,
above the predeclared economically material 1 bp/session. The reported
family-adjusted one-sided lower bounds for each contrast and both
costs remain descriptive. No broker-specific costs, actual receipt
latency, actual fills, account returns or profit guarantee.

## Reproduce

```
python scripts/orb_matched_control_development.py <reviewed-EURUSD-directory> <reviewed-XAUUSD-directory> report.json
```

The script validates the preregistered plan hash, clock-review hashes
and exact source archive hashes; fast/slow execution, signals and
economic threshold are not tuned on these outputs. The computed
full report contains every planned day receipt, including exclusions
and nontrades. The committed summary includes the full-report hash
and exact per-asset day-receipt digest. Statistical summaries were
recomputed twice from the same saved day receipts and were identical.
The full local report is retained in the development archive.

Next: gather fresh, independent preregistered quote-history periods
with sufficient complete weeks and compare the entire registered
family under realistic broker cost evidence. Retain this unsuccessful
development cohort; do not reuse it as independent performance data
or use it to optimize the lockbox.
