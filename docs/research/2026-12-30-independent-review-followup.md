# Independent review follow-up: exact v0.3.28 draft

Owner forwarded an independent review on 30 Dec 17:37 CAT. It cited
387 tests and old source line numbers. Checked exact protected draft head
`7b5273261f2bfb4e7165ef4a6a93c1b191323f0c` (v0.3.28, 1,065 full
local tests and four optional skips; all required hosted checks passed).
The independent review's defects mostly **remain reproducible**.
The older test count does not negate those findings.

## Findings and disposition

| Review claim | Current evidence | Disposition |
|---|---|---|
| Daily limit does not reset | Simulation snapshot initial equity 9,420 vs day baseline 10,000; 6% cap, 1% proposal, 20% lifetime drawdown limit. Initial reserve returned daily_loss; same trusted snapshot refreshed 30 days later still returned daily_loss, baseline 10,000. Durable fixture separately denies cross-day reserve/fill/refresh as day_baseline_unverified. | Confirmed missing *verified* rollover. Do not simply reset a stale losing baseline. Add an explicit calendar-bound, reconciled midnight mark/baseline in fixture ledger, retaining positions/reservations, high-water mark, halt and permanent post-loss ceilings, with missing boundary/restart tests. Actual broker day equity remains independently unverified. |
| Setup choice by hash ID | Using unchanged 11,136 bundled BTC M15 rows, 961 multi-setup same-direction candles; ID-min picks a strictly lower evidence score on 442 (45.99%). Exact historical replay already ranks evidence score descending. | Fixed runtime/replay selection discrepancy in this draft, deterministic ties; conflict abstention and all risk gates unchanged. |
| Volume-type dependence | Same candles with only volume_type changed exchange_traded to tick: FVG counts 2,348 to 439; BOS 916 to 595; other scanner counts unchanged. This is a scoring/threshold effect, not proof that tick volume is equivalent to real traded volume. | Confirmed portability weakness. Preserve detector and evidence distinction; predeclare volume-neutral geometric FVG/BOS challenger with independently validated broker/tick-volume evidence. No lowering threshold on the previously viewed BTC sample. |
| FVG displacement scoring uses third candle | scanner.py computes current-candle body/ATR/volume, reuses that candle score for three-bar FVG. The middle displacement candle isn't scored explicitly. | Confirmed implementation convention, not proof a particular ICT convention is profitable. Separate versioned middle-candle displacement challenger with causal ATR, both directions, equality/no-gap/missing volume and prefix invariance. Preserve baseline. |
| Missing Markov chains | No executable Markov implementation found in inspected Python source; regime and shock classification exist. | Candidate research gap: compare fixed past-only regime transition model with simple controls, no automatic trade promotion. |
| AMD/order flow unconnected | structure_context/strategy_overlay include AMD/CRT proxies; UnifiedRuntime can demand footprint/cross-source/session evidence. These are not proof of a full profitable AMD strategy. | Partial, not wholly absent. Validate exact source aggressor semantics, causal availability and independent benefit. |
| No market-session filters | Protected scanner detects candidates irrespective of session; runtime has gated session_affinity/day/precision checks. | Scanner session outputs intentionally not prefiltered; decision-level qualification exists, profitability not established. |
| No minimum lots | adaptive_exposure, broker_risk_preview and broker_account_risk implement min/max/step checks and reject infeasible sizes, read-only. | Partially implemented; actual demo execution/contract proof remains pending. No rounding up beyond risk budget. |

The review's negative BTC backtest agrees with the existing report:
1,076 hypothetical fixed-four-bar exits, approximately -52.5% proxy return
at 6bp; not independently profitable. The current README explicitly
describes an adaptive trading system with actual demo routing not yet
commissioned. In addition, the repo already contains
[historical bid/ask exit validation](2026-12-28-quote-exit-validation.md)
(45,260,900 recorded quotes, 35 fixed review episodes) and newer
[gold M5](2026-12-30-ema20-xau-development-matrix.md) and
[EURUSD M5](2026-12-30-ema20-channel-m5-variant-matrix.md) diagnostics.
These are quote-side hypothetical fills, **not actual broker fills**.
No reviewed evidence supports a real-money rollout.

## Narrow verified repair — selection consistency

The current paper simulator now chooses the highest scanner evidence
score among already direction-consistent setups, using setup type,
direction and stable ID as deterministic final tie-breaking.
The historic baseline scanner and replay logic are unchanged.
The paper coverage and decision policy fingerprint bind the new
selection policy ID; the trace exposes selected score. Previously
sealed receipts are not rewritten or used for new tuning. This fixes
a paper/historical **policy mismatch**, not a demonstration of
profit improvement or a new trade authorization.

The new fixture supplied a lower-scored lexically earlier ID (55 vs
70) to the same scanner/runtime path. Previously the runtime selected
the lower-ranked candidate; the targeted regression failed.
The corrected path is permutation-stable, tie deterministic, has a
bound receipt and still abstains on opposing signals without calling
the forecast or allocating risk.

Local v0.3.29 checks: reproduced failing regression (1 red, 1 conflict
test passed), then 83 related tests passed, 1,067 full regressions
passed and four optional skipped; compile, dependency consistency
and wheel build passed. Wheel SHA-256
`fa73ae8ca679f94bdf854be3de77d09945f70ae6a1e57c3c02201b5bf2a1200f`.
Exact hosted CI pending.
