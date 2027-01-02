# Multi-asset adaptive historical replay — 28 December 2026

**Decision: no promotion, no order route.** Repeated training can improve a
model only if its decisions generalize. A smaller loss or a single winning
trade is not proof of a profitable strategy. This is milestone 7 evidence,
not completion of milestone 8 (prospective demo) or 9 (release).

## BTCUSDT perpetual: actual exchange archives

The fixed experiment protocol was recorded before the archive download
(`dd5b200294c23c275739a5bed8ea455855bf0075de6a4779d4990f0732b03221`).
24 monthly exchange ZIPs and separate provider checksums were verified (8,688
H1 bars and 1,086 funding observations). January–June 2025 development;
January–June 2026 historical forward replay. This is a new exact experiment,
not necessarily globally unseen history. No July–December 2025 training
observations; there is a deliberate gap. Baseline uses existing protected
scanner and conservative stop/target handling. Frozen and adaptive variants
use the same opportunity stream, fixed depth-three RF, fixed .55 threshold;
adaptive refits monthly on labels resolved before a 24-hour embargo, using
at most trailing 365 calendar days. No parameter selection on this period.

| 20 bps + absolute actual funding | Baseline | Frozen hybrid | Adaptive hybrid |
|---|---:|---:|---:|
| Trades | 579 | 1 | 1 |
| Closed equity proxy return | -50.97% | -0.54% | +0.09% |
| Win rate | 36.79% | 0% | 100% (one trade) |
| Profit factor | 0.587 | 0 | undefined |
| Maximum closed drawdown | 53.37% | 0.54% | 0% |
| Sharpe | -7.483 | insufficient | insufficient |
| Sortino | -7.869 | insufficient | insufficient |
| Calmar | -1.431 | insufficient | insufficient |
| Raw Kelly diagnostic | -0.2584 | insufficient | insufficient |

Baseline remained negative even at 6 bp (-22.56%) and 12 bp (-36.33%).
Adaptive probabilities were slightly better than frozen (Brier 0.236340 vs
0.236398), but worse than their own prior-only comparator (0.234744). Only
one selected outcome means no statistically meaningful efficacy or claim of
win-rate improvement. No deployable configuration. Complete per-cost risk
metrics, monthly learning and source hashes are in the adjacent JSON.
Historical forward replay != prospective paper observation; none of these
are actual account fills or executable bid/ask returns.

## Engineering correction

The preceding exact revision failed required Linux CI: the scoring regression
imported NumPy before its optional dependency guard. Corrected that guard and
made the research-engine CI install the ML extra so the score test actually
runs. Windows installer and APEX integration passed that preceding revision.
Optional-media security audit remains separate and quarantined.

## Seven majors: independent indicative daily reference controls

Source: Federal Reserve H.10 via FRED combined CSV (DEXJPUS, DEXUSUK, DEXSZUS,
DEXCAUS, DEXUSAL, DEXUSEU, DEXUSNZ). 7,012 synchronized daily observations
per pair (49,084 pair-quotes), 4 January 1999–18 December 2026. The script
uses exact source hash, no forward fill, one complete quote embargo before
annual/initial selection, signal lag and 3 bp per side. Frozen selection
2010–2018, simulated forward 2019–2026; five candidate trend/reversion
rules, rolling preceding five years, hybrid only where both agree. This is
**not ICT/SMC intraday**: daily indicative quotes, nominal cost, no carry,
broker spread, tape, or actual orders. The table is not a cross-asset ranking.

| Pair | Baseline | Frozen | Rolling | Hybrid |
|---|---:|---:|---:|---:|
| USDJPY | +11.40% | -18.41% | -4.68% | -9.22% |
| GBPUSD | +7.97% | -27.12% | -2.61% | -10.29% |
| USDCHF | -4.44% | +6.21% | -9.03% | -2.25% |
| USDCAD | -26.89% | abstain | -7.95% | abstain |
| AUDUSD | -9.88% | -24.71% | -15.45% | -20.26% |
| EURUSD | +5.57% | -10.18% | -3.67% | -6.93% |
| NZDUSD | -50.76% | -23.39% | -29.35% | -27.48% |

Hybrid failed in every active pair. USDJPY hybrid won 60.9% of episodes and
still lost 9.22%; win rate alone is unreliable. USDCHF frozen positive but
27.26% drawdown and Sharpe 0.139. No qualifying portfolio or strategy.

## Gold, crude oil, Nasdaq and dollar index: M15 scanner proxy

TickerLayer get_history, 15-minute ascending, limit 5000 offset 0,
commodity symbols XAUUSD/WTIUSD and index symbols US100/USDX; date windows
2026-09-01 to 10-15, 10-16 to 11-25, 11-26 to 12-27 inclusive. Retrieved
2026-12-28 approximately 20:36 UTC. No next offset reported. Concatenated
response arrays as UTF-8 JSON.stringify, then SHA-256; raw provider bars
not redistributed. Counts per window: XAU 3055/2674/1909, WTI
3122/2737/1998, US100 0/462/496, USDX 0/1637/1703. Total 19,793 bars,
zero duplicate opens or invalid OHLCs. Missing early US100/USD data and gaps
are not imputed; exchange holiday calendar not independently verified.
Provider timestamps are bar opens, actual arrival unknown (close+1s assumed);
volume ignored (unknown type). US100 and USDX are provider index proxies,
not verified tradable futures/CFDs. WTI not a rolled futures series.

Existing scanner source hashes match current branch (scanner
a56cf247cd4d64d2868d8df69626a620ff98396c; contracts
6ad7cbb0ce901ae5f8120586eebdd6bc4731b384). Prefix invariance validated.
Second-next open, four-bar time exit, nonoverlap, no gaps across episode,
conflicting direction rejected. **Not full protected risk-governor/stop
execution**; fixed unit-notional signed log-return proxy. Development
Nov 4–25, later backtest Nov 26–Dec 17, rolling forward replay Dec 18–27.
Fixed family selection uses positive development mean and at least 18 samples;
hybrid 50/50 prior development score and last 20 matured family outcomes.
No real-time issuance or broker prices.

| 6bp round-trip | Later baseline | Later hybrid | Forward baseline | Forward hybrid |
|---|---:|---:|---:|---:|
| XAUUSD | -9.40% | -0.23% (6) | -2.86% (51) | abstain |
| WTIUSD | -11.67% | -2.26% (32) | -3.62% (50) | -2.62% (23) |
| US100 | -5.16% | -2.71% (17) | +0.17% (13) | abstain |
| USDX | -8.15% | abstain | -2.84% (44) | abstain |

Frozen WTI +0.11% (13) and US100 +0.88% (7) in final short replay,
but preceding losses -3.31% and -2.63%. At 12bp all hybrids abstained.
The short phases intentionally suppress annualized ratios rather than
presenting an unstable annual Sharpe/Sortino/Calmar as evidence. No selection
or qualification. These are deliberately different data/strategy scopes
from FX daily and BTC protected replay and must not be aggregated as one
portfolio return or one comparable asset-strength ranking.

### Reproduce
- `python -m scripts.hybrid_adaptive_replay ARCHIVE_DIR OUTPUT.json`
- `python scripts/hybrid_fx_reference.py EXACT_FRED_CSV OUTPUT.json`
- `python scripts/hybrid_market_scanner_reference.py EXACT_PROVIDER_JSON_DIR OUTPUT.json`

Hashes and derived metrics are in the three adjacent JSONs. No orders.
