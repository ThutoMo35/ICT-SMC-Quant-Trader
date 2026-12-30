# EMA20 M5 development matrix — frozen variants and spread stress

D4.11. Exact prior code head `0894693add22f0b725ce0881b95230f5603777b7`;
all three required hosted workflows passed (research-engine, APEX Windows,
Windows installer); the separately quarantined media check failed.
The strategy rules, source parser, and predeclared
[plan](2026-12-30-ema20-channel-m5-plan.md) are unchanged.
The two base/1× runs are **exactly equal** to the previous saved
base-only receipt. No final holdout data retrieved, no parameter changes
after seeing results, no broker orders, no promotion.

The new fixed runner `scripts/ema20_histdata_matrix.py` reuses the exact
reference replay and raw archive/parser/clock digests. Each of the
20 month/variant/spread cells replays independently from the start of
its month; equal tick/bar/gap counts within each month are required.
Original receipts cannot be overwritten. Reproducible command:

```bash
python scripts/ema20_histdata_matrix.py <verified-development-directory> <new-receipt.json> --workers 4
```

Actual source: HistData EURUSD Jan and July 2024, 3,639,864 distinct
bid/ask rows total, two separate scopes, not 36 million independent
observations. For clock provenance see
[development samples](2026-12-30-ema20-channel-m5-development-samples.md).
Output receipt SHA-256:
`166282a97f4b66c1878165a45055b70acfefedd3c0fe7c7baf6e5cf8f06c50f2`.

## Resolved-only performance

Gross R already reflects bid/ask execution using the stated spread
multiplier. 6bp and 12bp are hypothetical additional round-trip costs,
not verified broker commissions/slippage/carry. *Unknown* counts
a censored exposure (not a zero or a loss); no further entries after
a gap while an intent is active. No equity, Sharpe or Calmar claims:
lot specification and account valuation are unverified.
A dash means no resolved trades. Rows reuse the same sample and cannot
be summed into a diversified portfolio or independent efficacy test.

| Month | Variant | Spread | Closed | Unknown | Gross PF | Gross R | 6bp win% | 6bp PF | 6bp R | 12bp PF | 12bp R |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 202401 | base | 1 | 45 | 0 | 1.371 | 7.237 | 20.000 | 0.059 | -62.104 | 0.004 | -131.446 |
| 202401 | base | 2 | 36 | 0 | 1.409 | 5.885 | 22.222 | 0.078 | -37.886 | 0.006 | -81.657 |
| 202401 | color_agnostic | 1 | 72 | 0 | 1.465 | 14.233 | 16.667 | 0.040 | -111.029 | 0.002 | -236.291 |
| 202401 | color_agnostic | 2 | 54 | 0 | 1.625 | 12.183 | 20.370 | 0.061 | -59.751 | 0.004 | -131.685 |
| 202401 | h1_trend | 1 | 0 | 0 | — | — | — | — | — | — | — |
| 202401 | h1_trend | 2 | 0 | 0 | — | — | — | — | — | — | — |
| 202401 | session | 1 | 45 | 0 | 1.371 | 7.237 | 20.000 | 0.059 | -62.104 | 0.004 | -131.446 |
| 202401 | session | 2 | 36 | 0 | 1.409 | 5.885 | 22.222 | 0.078 | -37.886 | 0.006 | -81.657 |
| 202401 | minimum_rr | 1 | 27 | 0 | 1.496 | 6.619 | 33.333 | 0.094 | -37.687 | 0.006 | -81.993 |
| 202401 | minimum_rr | 2 | 18 | 0 | 1.713 | 5.844 | 44.444 | 0.172 | -15.487 | 0.012 | -36.818 |
| 202407 | base | 1 | 17 | 1 | 0.678 | -2.709 | 0.000 | 0.000 | -52.260 | 0.000 | -101.812 |
| 202407 | base | 2 | 19 | 0 | 0.717 | -2.588 | 5.263 | 0.010 | -40.728 | 0.000 | -78.867 |
| 202407 | color_agnostic | 1 | 27 | 1 | 1.158 | 1.825 | 0.000 | 0.000 | -78.814 | 0.000 | -159.454 |
| 202407 | color_agnostic | 2 | 32 | 0 | 0.801 | -3.093 | 3.125 | 0.006 | -71.058 | 0.000 | -139.024 |
| 202407 | h1_trend | 1 | 0 | 0 | — | — | — | — | — | — | — |
| 202407 | h1_trend | 2 | 0 | 0 | — | — | — | — | — | — | — |
| 202407 | session | 1 | 17 | 1 | 0.678 | -2.709 | 0.000 | 0.000 | -52.260 | 0.000 | -101.812 |
| 202407 | session | 2 | 19 | 0 | 0.717 | -2.588 | 5.263 | 0.010 | -40.728 | 0.000 | -78.867 |
| 202407 | minimum_rr | 1 | 17 | 0 | 0.931 | -0.718 | 5.882 | 0.008 | -59.237 | 0.000 | -117.755 |
| 202407 | minimum_rr | 2 | 5 | 0 | 1.078 | 0.233 | 20.000 | 0.031 | -12.410 | 0.000 | -25.054 |

## Interpretation and gate

- All 16 cells with resolved trades had negative net R at both additional
  cost levels. The four H1 trend cells produced zero signals under
  the unchanged H1 contiguous-history and alignment policy; these
  are non-results, not profitable strategies. The strict gap policy
  resets H1 warm-up as well as channel warm-up.
- London/New York filtering produced exactly the same event lists
  as base in all four sampled month/spread matches. No incremental
  advantage in these scopes; do not count them as independent trades.
- In January the one-change minimum-RR gate had the highest 6bp PF
  among 1× spread rows (0.094, 27 closed), but still lost 37.687R.
  At 2× spread it had PF 0.172 (18 closures); in July 0.031
  (5 closures). Different fills/censoring change the sample;
  this is not evidence wider spreads improve execution. All gross
  positives vanished under 6bp additional friction.
- Total study coverage is two reviewed months of one instrument, not
  the requested ten markets/two years. No cell meets the >=200
  held-out trade or independent profitability requirements. Actual
  commission, carry, execution latency and 2× calibrated slippage are
  not tested; the two cost levels are sensitivity scenarios only.
  No final lockbox access, no further optimization on these samples.

Next: broaden independently verified development archive coverage,
validate clock and costs, and build/test the standalone tester-only
implementation against the reference. Continue other independent
model validation when data is unavailable; never lower the
qualification thresholds to make this challenger pass.
