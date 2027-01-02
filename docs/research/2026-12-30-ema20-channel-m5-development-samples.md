# D4.10 EMA20 M5 reference implementation and development sample results

Plan registered at `56759cd57836977713cefb729aa9559dfbfec88d`; plan
SHA-256 `7137c37bc9892bcdba1ee07108f509e915ccba45f0d1b7b6a770e2f0234aaf85`
unchanged. Required hosted checks passed on that exact documentation
commit: [APEX](https://github.com/ThutoMo35/ICT-SMC-Quant-Trader/actions/runs/52747101840),
[installer](https://github.com/ThutoMo35/ICT-SMC-Quant-Trader/actions/runs/52747101899)
and [research](https://github.com/ThutoMo35/ICT-SMC-Quant-Trader/actions/runs/52747101886).
Optional media remains quarantined.

## Source and clock evidence

Public [HistData generic ASCII EURUSD ticks](https://www.histdata.com/download-free-forex-data/)
for January and July 2024 were downloaded with separate coverage reports.
Month archive hashes:
- Jan: `9a4ae15d87abff93311cc60adf7fe83de9078664c6baaf2984fcc70f160b3da9`
- Jul: `d46ff671cd5fd65c605d7c03496217dcbca3ed39086dc3afe202f193f518442c`

2,176,113 and 1,463,751 quote rows respectively; no malformed, crossed,
exact duplicate, same timestamp or out-of-order rows detected. Archive
and separate status reports match, but do not list every measured gap.
Vendor [format documentation](https://www.histdata.com/f-a-q/data-files-detailed-specification/)
says fixed EST. For these two samples, actual clock matches
America/New_York. [January BLS release](https://www.bls.gov/news.release/archives/empsit_01052024.htm)
13:30 UTC and [July release](https://www.bls.gov/news.release/archives/empsit_07052024.htm)
12:30 UTC align with the largest 1-minute range in each sampled 10–16 UTC
window. July 360 consecutive common returns versus TickerLayer:
Pearson 0.83825 (New York) vs 0.03959 (fixed EST), median absolute close
discrepancy 0.3695 vs 4.2507 bps. Jan correlation 0.93687 under either
winter clock. SiftingIO closed minute prices match HistData exactly
on these two dates and are not counted as independent source confirmation.
This is a two-month clock finding only; verify every new month and
instrument, including DST transitions, separately.

Clock review receipt SHA-256
`5955b1e971ad9850c972b16dab346e58293aa1b1353933003b57fb5dbe65703e`.
888 intertick intervals >60s across both months, including weekend
closures. These are coverage intervals, not all proven vendor outages.

## Implementation

New research-only `ema20_channel.py` uses canonical MarketBar, TickQuote
and DST-aware session profile, with no changes to scanner or risk authority.
Streaming EMA20 high/close/low initializes on 20 complete contiguous M5
bars: minimum 100 contiguous closed bars before setups. Strict wick
inside/outside, directional candle colors or separately fixed
color-agnostic variant, confirmed H1 EMA50 only after 50 complete aligned
hours, London/NY session, and min-RR alternative. No strategy selection.
Pending price uses fixed one tick and known decision spread with decimal
rounding, no signal-candle execution. Trigger on correct quote side,
expire at end of immediately following M5 bar, reject wide spread and
already reached target. Target updates only on subsequent closed bars;
stop cannot widen; protective losses fill at observed adverse quote,
including jumps, stop precedes target in ambiguous simultaneous condition.
Replay logs ignored existing/halted signals, rejected/expired/pending and
observed hypothetical fills. Fixed 60-second maximum intertick gap and
bar-edge lateness for this historical diagnostic, selected before looking
at trade outcomes; not an actual live freshness limit. Missing coverage
resets warmup, and a gap during a pending/open intent makes its outcome
unresolved, halting further new entries for that replay scope. No
assumption of flat exposure. Window boundary unresolved remains explicit.
Quote-side prices already incorporate spread. Extra 6 and 12 bps are
hypothetical round-trip costs, not measured commissions or slippage;
spread doubling available separately. Carry costs not verified. Scorecard
reports closed subset normalized intended-risk R only, no invented NAV,
currency or sizing. OHLC-only ambiguity replay and native MQL5 Strategy
Tester parity remain separate work.

Source checksums, clock receipt and plan enforced by
`scripts/ema20_histdata_development.py`; it reads ONLY the two known
development archives. For the first empirical smoke replay, base variant
only, observed quote granularity 0.00001 assumed, not verified broker
minimum tick/contract. Separate month scopes, not continuous portfolio
performance. All five variant implementations have engineering tests,
but **no comparative market test of variants yet**.

## First base-only empirical development replay

| Raw archive | Ticks | Complete M5 bars | Detected signals | Hypothetical closed | Unknown | Gross after spread PF | 6bp extra PF | 6bp mean R |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Jan 2024 | 2,176,113 | 6,093 | 76 | 45 | 0 | 1.3715 | 0.0593 | -1.3801 |
| Jul 2024 | 1,463,751 | 6,051 | 51 | 17 | 1 | 0.6781 | 0.0000 | -3.0741 |

Jan pre-extra-cost win rate 57.78%, after 6bp 20%; cumulative 6bp
net -62.1045R, 12bp -131.4460R. July 52.94% before extra cost,
0% after 6bp; -52.2604R and -101.8123R on the *resolved subset*,
one unresolved gap and 24 subsequent detected signals not allowed to
create hypothetical exposure. Do not claim complete July results or
combine as an account equity series. Both samples fail cost-stressed
profitability, have far fewer than 200 closures, and are development
only. No final holdout read; no actual trade placed. No recommendation
for demo or live. The result is useful despite being negative: this
scalping rule is sensitive to friction and quote evidence.

Local persistent replay receipt SHA-256
`2990960a00c6ba7aaaf2b79454acf504d1b47514a340f4c905a044e436723e4d`.
Next: deterministic variant and twofold-spread stress comparison
on eligible development-only samples, no parameter search from these
results; acquire and independently verify more development archives.
Complete tester-only MQL5 reference and two-year assessment before
any final held-out conclusion. No release or execution authority.

Local v0.3.26 verification: initial new-feature import regression
reproduced against the base, then eight targeted tests passed. Full
suite 1,056 passed, four optional skipped; compile, dependency
consistency and wheel passed. Wheel SHA-256
`32eb658c6704aee33f8387949d703867f21f9907cadad66cc287c2f4e9857820`.
Hosted CI pending for this exact change.
