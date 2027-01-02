# EMA20 M5: gold development-source verification and variant matrix

D4.12. Prior exact v0.3.27 head `52064839fcbf9c637c6b4bd6794cb4384e8b5800`
passed all three required hosted workflows (research-engine 52766609770,
APEX 52766609801, installer 52766609661). Optional media remained
quarantined. Same frozen strategy and [plan](2026-12-30-ema20-channel-m5-plan.md),
same separation of development and final holdout. No data after the
development cutoff were downloaded or evaluated in this study.

## Source scope and clock review

[HistData free ASCII tick catalogue](https://www.histdata.com/download-free-forex-data/)
listed XAU/USD since March 2009, as well as all seven major FX pairs,
WTI/USD and the provider label NSX/USD. The latter two need exact
instrument/venue validation, not a proxy substitution. Acquired the
January and July 2024 XAUUSD ZIPs and separate status reports only.
Archive members were exact expected names; the embedded and separately
downloaded report contents agreed. All quotes are **source data, not
verified MT5 broker fills or contract specs**.

| Metric | January 2024 | July 2024 |
|---|---:|---:|
| Tick rows | 3,062,220 | 5,682,739 |
| Invalid, crossed, exact adjacent duplicate, equal timestamp, out-of-order rows | 0 each | 0 each |
| Observed gaps >5 seconds | 46,068 | 22,022 |
| Observed gaps >60 seconds | 38 | 48 |
| Vendor reported gap lines | 28 | 28 |
| Distinct raw minute buckets | 30,328 | 31,587 |
| Observed price grid (USD) | 0.001 | 0.001 |

The gap counts include scheduled market closures. They are not a count
of proven missing ticks; vendor reports are not exhaustive. The grid is
the common observed price increment from all quote decimals (integer
micro-unit GCD 1,000), not the broker's minimum tradable tick size.

Archived raw local times were tested against TickerLayer's UTC XAUUSD
commodity one-minute bars on Jan 5 and Jul 5, 10–16 UTC (361 paired
closes, 360 consecutive return pairs each). The data are independently
timed by reference timestamps, but provider data lineage is not proven
independent. SiftingIO forex XAUUSD returned INVALID_ARGUMENT both
dates; it is not a second successful reference. No price provider was
substituted.

| Month | Clock hypothesis | Return Pearson r | Median absolute close difference (bps) |
|---|---|---:|---:|
| January | Fixed EST / New York | 0.885920 | 0.367672 |
| July | Fixed EST | 0.029001 | 11.985125 |
| July | America/New_York | 0.831818 | 0.515808 |

The gold quote range peaks at 13:30 UTC in January and 12:30 UTC in
July under New York time, agreeing with the NFP release windows;
the reference maximum ranges were at 13:32 and 12:32 respectively.
HistData July release minute had a 78.84bp range while TickerLayer
showed 17.17bp for that minute, so the clock agreement does not
establish quote/range parity. New York clock frozen for these
two files only; other months, including DST transitions, remain
subject to review. Timestamp choice was made before any strategy
evaluation.

SHA-256 receipts:
- Jan ZIP `5b73733b7e1fcc5f10943602d83e54396338f7e106a2f80f03605eabf37a8990`,
  status `2e71245af32d8bd3cc588c8432f0d8f89ae5572961d2ffacfe750e18358fffc3`.
- Jul ZIP `cec29b35b592b3ca9810b84e0af81ea6e84af78d1d16f22e2ee2eb4bddb7c810`,
  status `230c82bc5960586d7ccb5d1ec69103c4b567b101a617194acd9fefcf5c43802e`.
- Clock review `df5f9c398acf7333f3dd01d8eac5cb4b49aa5f3c625f57468a44d560025d2878`,
  clock script `d26199e9b779e8f1259fba00762251311e81ade90dd6e5f628ef0160d34451cb`.
- Jan UTC reference projection `2954a29bb561f11a1f97069df4f96a09ef48d8cba4b9ad9fe407cfea83826bd6`;
  Jul UTC reference projection `4f88bedb607365efca56cced68ac3ad77425e045fc33d535ff3922c790ba7bf2`.

## Fixed matrix

Extend the existing bounded runner with explicit instrument/clock/archive
bindings and two distinct observed price grids; default EURUSD behavior
retained. No alternate venue ticker accepted and no arbitrary window
argument. Each scenario independently replays the exact 8,744,959 unique
source rows across its two monthly windows. Counts are not 87 million
independent observations. The executed command is

```bash
python scripts/ema20_histdata_matrix.py <reviewed-gold-directory> <new-receipt.json> --instrument XAUUSD --workers 4
```

Gross R includes quote-side spread. Net columns are hypothetical extra
6/12bp per round trip, not verified commission, slippage or funding.
An unknown gap outcome is censored and halts further entries in that
cell. No account equity path, broker lot/tick-value or actual return
claim. See [EURUSD comparison](2026-12-30-ema20-channel-m5-variant-matrix.md).

Receipt SHA-256: `c8368544e7be2ebac8432631cb31324435370eaacd7f8ec93920322d75c49a61`

| Month | Variant | Spread | Closed | Unknown | Gross PF | Gross R | 6bp win% | 6bp PF | 6bp R | 12bp PF | 12bp R |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 202401 | base | 1 | 25 | 0 | 0.299 | -12.487 | 16.000 | 0.069 | -25.988 | 0.016 | -39.488 |
| 202401 | base | 2 | 2 | 0 | 0.000 | -1.041 | 0.000 | 0.000 | -1.573 | 0.000 | -2.105 |
| 202401 | color_agnostic | 1 | 33 | 1 | 0.301 | -16.022 | 18.182 | 0.067 | -34.182 | 0.006 | -52.343 |
| 202401 | color_agnostic | 2 | 6 | 0 | 0.833 | -0.346 | 50.000 | 0.260 | -2.158 | 0.000 | -3.970 |
| 202401 | h1_trend | 1 | 0 | 0 | — | — | — | — | — | — | — |
| 202401 | h1_trend | 2 | 0 | 0 | — | — | — | — | — | — | — |
| 202401 | session | 1 | 24 | 0 | 0.319 | -11.407 | 16.667 | 0.073 | -24.294 | 0.017 | -37.181 |
| 202401 | session | 2 | 2 | 0 | 0.000 | -1.041 | 0.000 | 0.000 | -1.573 | 0.000 | -2.105 |
| 202401 | minimum_rr | 1 | 11 | 0 | 0.294 | -6.725 | 18.182 | 0.116 | -13.208 | 0.032 | -19.690 |
| 202401 | minimum_rr | 2 | 0 | 0 | — | — | — | — | — | — | — |
| 202407 | base | 1 | 58 | 0 | 0.457 | -17.450 | 24.138 | 0.073 | -49.254 | 0.006 | -81.058 |
| 202407 | base | 2 | 16 | 0 | 0.810 | -1.011 | 50.000 | 0.232 | -6.080 | 0.022 | -11.149 |
| 202407 | color_agnostic | 1 | 81 | 1 | 0.427 | -27.202 | 23.457 | 0.083 | -71.370 | 0.011 | -115.539 |
| 202407 | color_agnostic | 2 | 21 | 0 | 1.066 | 0.422 | 57.143 | 0.329 | -6.217 | 0.045 | -12.857 |
| 202407 | h1_trend | 1 | 0 | 0 | — | — | — | — | — | — | — |
| 202407 | h1_trend | 2 | 0 | 0 | — | — | — | — | — | — | — |
| 202407 | session | 1 | 58 | 0 | 0.457 | -17.450 | 24.138 | 0.073 | -49.254 | 0.006 | -81.058 |
| 202407 | session | 2 | 16 | 0 | 0.810 | -1.011 | 50.000 | 0.232 | -6.080 | 0.022 | -11.149 |
| 202407 | minimum_rr | 1 | 22 | 0 | 0.199 | -14.968 | 18.182 | 0.058 | -27.781 | 0.004 | -40.594 |
| 202407 | minimum_rr | 2 | 2 | 0 | 0.288 | -0.720 | 50.000 | 0.052 | -1.319 | 0.000 | -1.918 |

## Interpretation

All 15 traded gold cells were negative after each hypothetical additional
cost; five produced no resolved trades. Base at observed spread lost
12.487R (25 closures, PF .299) and 17.450R (58 closures, PF .457)
before extra costs. Color-agnostic July doubled-spread cell had a small
gross positive .422R on 21 trades but lost 6.217R (PF .329) at 6bp.
It is not evidence of improvement due to spread; stricter spread
rejections and different fills select a different set. The four H1
cells had zero signals, plus January minimum-RR at doubled spread
had zero closures. Unknown gaps in color-agnostic January/July 1×
cells were retained as unresolved. No strategy passed. Combined with
EURUSD, all 31 traded cells across 40 matrix cells were net negative
at each additional cost, but these are repeated scenario evaluations,
not 31 independent strategies or a whole-market conclusion.

No relaxation of spread or gap gates, no final holdout access, no
live or demo orders. Actual calibrated slippage, carry and broker
contract sizes remain missing. Further development-only major FX
and exact WTI/Nasdaq venue checks remain pending. Broader agent/RAG,
UI and learning improvements are tracked independently of strategy
qualification.

Local v0.3.28: 17 targeted checks, 1,065 full regression passes, four
optional skips; compile, dependency consistency, and wheel passed.
Wheel SHA-256:
`572935a3b056fb8be2c927f0f4c3212ffedd14cf902dab5897055df27a0c6d90`.
Exact hosted checks pending.
