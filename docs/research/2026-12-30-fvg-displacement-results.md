# D4.15 — directional middle versus third FVG displacement

D3.8 exact 9307b5873b8564d8330e08e024a8922dc2ed041d required hosted
checks all passed (research-engine 52804548253, APEX Windows 52804548138,
Windows installer 52804548341). Optional media remains quarantined.

Versioned `assess_fvg_displacement` reuses the D4.14 volume-neutral,
strict closed-M15 geometry and canonical true-range implementation.
It returns a non-executable observation with both candle assessments,
directional signed body, reference time, causal ATR14, body/ATR ratio
and threshold flag. The middle ATR ends at the middle candle; a valid
price gap is still confirmed only by the third close and all receipts.
Zero/nonfinite ATR abstains, opposite-direction displacement fails.
Protected scanner and geometry source blobs unchanged
(`a56cf247cd4d64d2868d8df69626a620ff98396c` and
`3460a12dab66f47075f22c8073e9ff4104d529a3` respectively). No score,
threshold, authorization or trade path outside the research study changes.

Frozen [plan](2026-12-30-fvg-displacement-plan.md) SHA-256
`342f173092423e46bdf3be6b4ee2336becd67b98dfa2f53d301441ae4e280aa1`.
Reproduction:
`python scripts/fvg_displacement_development.py <reviewed-EURUSD-dir> <reviewed-XAUUSD-dir> <new-receipt.json>`.
Both exact archive and clock review digests required. Previously reviewed
development samples, not a pristine holdout. No new fitting or tuning.
EURUSD geometry control reproduced D4.14 exact results at all three costs.
XAUUSD archives were previously used for EMA20, not FVG study.

| Asset | Month | Quotes | Retained M15 | Dropped M15 | Contiguous segments |
|---|---|---:|---:|---:|---:|
| EURUSD | Jan 2024 | 2,176,113 | 1,949 | 171 | 102 |
| EURUSD | Jul 2024 | 1,463,751 | 1,878 | 330 | 147 |
| XAUUSD | Jan 2024 | 3,062,220 | 1,991 | 31 | 28 |
| XAUUSD | Jul 2024 | 5,682,739 | 2,069 | 37 | 32 |

| Asset/month | Policy | Observations | Episodes | Gross log bp (spread included) | Mean log bp at +6 bp | PF at +6 bp | PF at +12 bp |
|---|---|---:|---:|---:|---:|---:|---:|
| EUR Jan | geometry | 240 | 100 | 1.360 | -4.640 | .323 | .097 |
| EUR Jan | third | 27 | 22 | 1.931 | -4.069 | .459 | .149 |
| EUR Jan | middle | 109 | 72 | .480 | -5.520 | .259 | .080 |
| EUR Jul | geometry | 203 | 84 | .407 | -5.593 | .157 | .043 |
| EUR Jul | third | 35 | 23 | 1.086 | -4.914 | .246 | .043 |
| EUR Jul | middle | 93 | 56 | -.437 | -6.437 | .132 | .033 |
| XAU Jan | geometry | 292 | 145 | -.318 | -6.318 | .351 | .134 |
| XAU Jan | third | 43 | 32 | -6.046 | -12.046 | .225 | .124 |
| XAU Jan | middle | 147 | 98 | -.334 | -6.334 | .399 | .175 |
| XAU Jul | geometry | 301 | 143 | -.768 | -6.768 | .384 | .180 |
| XAU Jul | third | 49 | 38 | -1.006 | -7.006 | .309 | .119 |
| XAU Jul | middle | 148 | 93 | -1.572 | -7.572 | .363 | .181 |

12,384,823 source quotes, 7,887 retained M15 bars. Of 1,036 FVG
observations, 154 passed the third-aligned check and 497 passed the
middle-aligned check; 73 passed both, 81 third only, 424 middle only,
458 neither. The middle rule is more inclusive but worsened mean net
log return in three of four asset/month comparisons. Gold January
improved relative to third but remained negative. All twelve cells
negative at both extra-cost levels; no qualifying net edge.
Different episode counts and time selection are not matched independent
returns. Cost model includes observed spread with hypothetical extra
0/6/12 bps, not measured broker slippage/commission. These are
nonoverlapping fixed-horizon event-study episodes per policy, not a
stop/target, sizing, funding or actual broker trade validation.

[Machine receipt](2026-12-30-fvg-displacement-receipt.json), SHA-256
`b99409125c26ea0a737038c380691b14cb0c8c9137b258909665959ebb4ee6f5`.
Includes per-direction overlap, win rates, closure drawdown, profit
factor status and coverage; PF is a ratio of log returns, not dollar
trade P&L. No sealed holdout read, no promotion or order authority.

Verification v0.3.33: initially missing assessment API reproduced;
35 focused checks passed, 1,121 full tests passed, five skipped
(four optional, one Windows-only). Compile, dependency check and
offline wheel build passed. Wheel SHA-256
`588552515828b0a1d4816699d16f5a1fab7e3c749018e449c297279c679539e4`.
Exact required hosted CI pending.
