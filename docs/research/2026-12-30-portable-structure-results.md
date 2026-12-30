# D4.14 — volume-independent M15 structure observation

Prerequisite D5.1 exact 2c3805cf53973d25db30a968e532c3cafc043b5c:
all three required hosted checks passed (52788517952, 52788517937,
52788517938). Optional media audit remains quarantined.

Implementation: `observe_structure` calls the canonical scanner with its
score threshold disabled **for diagnostic geometry only**. It does not
return a SetupCandidate or modify the protected scanner, risk gate, or
any execution path. Price-only component total is deliberately unnormalized;
observed volume and its type remain separate. A candidate's third-candle
scoring remains unchanged for this one-change experiment. FVG middle-candle
displacement is a separate untested hypothesis.

Two development archives (different source/instrument from the BTC review,
previously used for EMA20, not a pristine holdout). Frozen
[protocol](2026-12-30-portable-structure-plan.md), SHA-256
`0c9b16f06e33b8974cf273c554b93cd487c88f124a1abc7617ecdbd743957e1a`.
Reproducible command:
`python scripts/portable_structure_development.py <reviewed-EURUSD-directory> <new-receipt.json>`.
The original clock and archive hashes must match. Source timestamps
interpreted using prior New York clock review. Bar availability is
reconstructed from archived quotes; no proof of live delivery times.
3,639,864 quote rows; Jan 1,949 retained M15 bars, 171 dropped, 102
contiguous segments; July 1,878 retained, 330 dropped, 147 segments.
The first bar after a >60s cross-boundary gap is also excluded.
Identical geometry across positive tick, positive exchange-traded,
zero unknown and zero tick volume labels in both archives. Relabelled
series are a counterfactual check, not additional samples.

| Month | Pattern | Policy | Observations | Nonoverlap episodes | Gross mean log bps (spread included) | Net mean log bps at +6bp | Log-return PF at +6bp | Log-return PF at +12bp |
|---|---|---|---:|---:|---:|---:|---:|---:|
| Jan | BOS | baseline | 64 | 39 | 0.1372 | -5.8628 | .355 | .139 |
| Jan | BOS | geometry | 127 | 57 | 1.7684 | -4.2316 | .384 | .120 |
| Jan | FVG | baseline | 30 | 24 | 1.5421 | -4.4579 | .416 | .134 |
| Jan | FVG | geometry | 240 | 100 | 1.3601 | -4.6399 | .323 | .097 |
| July | BOS | baseline | 51 | 31 | 0.7577 | -5.2423 | .177 | .058 |
| July | BOS | geometry | 105 | 48 | -0.0843 | -6.0843 | .106 | .035 |
| July | FVG | baseline | 39 | 26 | 0.0442 | -5.9558 | .193 | .035 |
| July | FVG | geometry | 203 | 84 | 0.4066 | -5.5934 | .157 | .043 |

Baseline: 184 observations (69 FVG, 115 BOS);
geometry: 675 observations (443 FVG, 232 BOS); these are overlapping patterns, not
independent bets. Different nonoverlap episode selection/order means
not matched trade-level performance comparisons. All eight cells
negative under each additional cost. Profit factor here is ratio of
winning and losing **log returns**; not actual dollar profit factor.
The own-source spread is included; +6/+12bp are hypothetical additional
round-trip costs, not measured broker commissions/slippage. No stops,
targets, sizing, funding or broker fills in this event study. Closure
drawdown, win rates and cost sensitivity in the [machine receipt](2026-12-30-portable-structure-receipt.json),
SHA-256 `a47e0774c1c05f67bb2bebeddb815e7192bbe02d9081eb49f1e7f7b37c3a36f8`.
No qualifying improvement, no new order authority, no holdout access.

Verification v0.3.31: missing observation API initially failed test
collection; 25 focused checks (including unchanged core scanner tests)
passed after implementation, 1,100 full regression tests passed, four
optional skipped. Compile, dependency consistency and wheel build passed.
Canonical scanner Git blob unchanged `a56cf247cd4d64d2868d8df69626a620ff98396c`.
Wheel SHA-256 `137f4ddec7e48f942c1c62307fc5c5076cc04efaedcd8b42c284a41b9fcf809d`.
Required hosted checks remain pending for this change.
