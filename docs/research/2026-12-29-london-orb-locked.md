# Work package 7: fixed EURUSD London ORB, independent 2026 evaluation

Predeclared before retrieval: use the completed 08:00–10:00 Europe/London
range; only first subsequent hourly close outside the range by noon; entry
at the next same-day hourly open; opposite range edge stop, adverse open-gap
exit, stop-first; flat by 16:00 local. One trade per day, fixed 1% equity
notional allocation (unlevered), no martingale or parameter selection.
Development 2024–2025; untouched evaluation 2026 through Dec 27 within this
experiment. NY/London DST via IANA timezone. Require at least 100 evaluation
trades, positive net expectancy, 95% five-session block bootstrap lower bound
above zero, PF>1.2, and positive expectancy under double modeled cost (4bp).
Only 2/4/8bp round-trip cost assumptions were predeclared; zero-cost results
are post-run diagnostics on the same fixed trades, not a new promotion gate.

TickerLayer historical EURUSD H1: 18,438 unique validated OHLC bars from six
half-year requests; bid/ask side and true spread unavailable, volume missing.
Development: 514 complete London sessions, 213 trades; 9 missing weekdays.
Evaluation: 256 complete sessions, 127 trades; one missing weekday. Holidays
are not independently resolved. Cost assumptions are sensitivity, not broker
friction observations. Raw vendor payloads not redistributed; per-file SHA256
and acquisition scope in [results](2026-12-29-london-orb-locked.json).
Replay script: `python scripts/london_orb_locked_replay.py --input-dir <local-chunks> --output <result.json>`.

| Fixed evaluation metric | 2bp | 4bp | 8bp |
|---|---:|---:|---:|
| Trade count | 127 | 127 | 127 |
| Win rate | 41.73% | 36.22% | 29.13% |
| Net expectancy (bp per trade, unscaled) | -2.823 | -4.823 | -8.823 |
| PF | 0.671 | 0.509 | 0.296 |
| Bootstrap 95% interval (bp per trade) | [-5.648, 0.216] | [-7.648,-1.784] | [-11.648,-5.784] |
| Annualized Sharpe, session proxy | -1.744 | -2.944 | -5.177 |
| Sortino, session proxy | -2.362 | -3.674 | -5.652 |
| Calmar, session proxy | -0.736 | -0.854 | -0.953 |
| Raw Kelly | -20.42% | -34.96% | -69.20% |
| Closed-session drawdown, 1% notional proxy | 0.04797% | 0.07055% | 0.11571% |
| Closed-session net return, 1% notional proxy | -0.03585% | -0.06123% | -0.11199% |

Zero-cost evaluation gross expectancy -0.823 bp, PF 0.890; the negative result
is not explained by execution friction alone. At 2bp, development expectancy
-1.283 bp, PF 0.871. The tiny proxy drawdown is a consequence of the 1%
notional allocation, not leveraged broker risk. No actual fills, mark-to-market
equity or broker order-cost receipts. No model or strategy promotion; capped
Kelly zero. The existing HCIDM optimization review now records the rejected
scope. Do not retune this evaluated sample or claim strategy-wide failure
from one fixed variant. Milestone 7 still requires independent profitable
net expectancy, not a positive win rate or a passing software test.
