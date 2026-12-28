# Trading-day and standalone/combined strategy decision policy

Prior exact head 7fbaddd85950b06fc65770c0fb12df2b871040f3 passed all three
required GitHub CI workflows. Optional media stays quarantined. Milestone
seven profitability not passed; actual MT5 account commissioning pending.

## How the brain should trade

A setup is a conditional hypothesis, not permission. Use one predefined rule
or one predefined combination, then independently require matching temporal
scope, market regime/news, top-down structure, a precise entry with stop
invalidation and target, positive after-cost expectancy, calibrated evidence,
and hard risk authorization. Never size up after losses. Stay neutral if
ambiguous, conflicting, unvalidated or stale. There is no universal "good
Tuesday" across assets, strategies, sessions, costs or market regimes.

| Mode | Detection and planned interpretation |
|---|---|
| Standalone ICT/SMC | Confirmed structure or liquidity sweep, BOS/CISD displacement, valid zone formation; use actual zone retest/entry validation where required, not a label alone. |
| Standalone CRT | Prior candle range raid and reclaim; reject the double-side ambiguity. |
| Standalone ORB | Complete first two M15 opening candles, directional close beyond range; optional retest/acceptance profile. Do not enter before range is established. |
| Standalone Keltner breakout/reversion | Channel expansion or flat-channel rejection with the respective rule; these are different regimes. |
| Standalone Pretzel proxy | Stochastic recross and directional trend/counter-candle break; mechanical proxy, not an exact discretionary strategy. |
| SMC + CRT | Current unopposed SMC anchor and CRT agreement on current/last two closed candles within same decision session/day/killzone. |
| SMC + ORB | Current unopposed SMC anchor and compatible ORB within the same causal window; do not use prior session's opening signal. |
| SMC + channel | Current anchor and channel-family agreement; conflicting breakout/reversion directions abstain. |

ICT and SMC overlap; BOS/FVG/OB/sweeps often derive from the same price
movement and are grouped into a single structure family, **not** multiple
independent votes. CRT/ORB/indicator agreement is also not proof of statistical
independence. One selected combination is one risk episode, not independent
orders per signal. Do not add all signals, universally vote or let an
indicator override a risk stop. Composition is predeclared and prefix-causal.

Execution example as a conditional education/test protocol, not current
trade advice: bullish daily/H4/H1/M30 bias -> established London opening
range -> sell-side liquidity raid/reclaim -> bullish displacement and
confirmed FVG -> closed M15 confirmation -> subsequent M1 retest/trigger
within valid zone, stop outside invalidated structure, target defined in
advance with costs, independent fixed-risk cap. If opening range and
structure conflict or news/quotes are not qualified, abstain. A standalone
ORB has its own range-break trigger; no need to invent five correlated
votes. The optional guarded M1 profile and news/risk gates remain separate.

## Implemented and test data

- Existing session matrix's 15 standalone signal rules now have a dedicated
  protected weekday replay and three combination policies in shared
  cross-strategy inference. Each combination requires current SMC evidence,
  same-scope recent support, no opposing participating-family directions.
  CAT weekday uses entry local day; distinct assets and days remain separate.
- Shared protected-horizon stop logic now handles M15 step (previous H1
  default unchanged); archive loader supports M15 and existing H1.
- Optional runtime `strategy_rule=...` checks selected standalone or
  combined evidence before forecasting, and `require_day_affinity=True,
  day_discovery=..., day_evaluation=...` checks exact symbol/venue/rule/day,
  frozen receipt hash, past period, selected identity and recomputed holdout
  thresholds. No qualified day defaults to abstention, no direction or
  sizing authority. Existing protected v1 scanner remains a separate
  prerequisite for its paper execution route; new standalone signals and
  combined policies are independently executable in historical replay, **not**
  unrestricted standalone broker routes. No runtime candidate is promoted.
- Frozen protocol SHA256 before data download:
  0d5c30d80bc912f4493e7cc49a1e41a8e8ef5bec4e13192298466c25745bf710.
  Real Binance BTC/ETH/XRP perpetual M15 Jul-Dec 2022, 36 monthly verified
  kline/funding archives: 52,992 bars, 1,656 funding events. Costs 6/12/20
  bps all-in plus adverse absolute historical funding proxy, nominal stop
  risk <=0.5% of hypothetical equity and exposure <=1x. Second-next open,
  1.5 ATR14 stop and 2R target, 4 M15 bars maximum, gap stop at adverse open,
  stop first in ambiguous OHLC. Nonoverlap per strategy/day path. Historical
  receipt timing assumed, no actual book fill, news calendar, broker
  commission, portfolio-level simultaneous risk or actual account NAV.
- 18 rules x 7 CAT weekdays x 3 assets = 378 day-specific cells and
  54 unrestricted-weekday controls. At stressed 20bps plus funding, accept
  only >=40 episodes, >=15 distinct entry days, positive mean, PF>=1.2,
  >=55% positive active days, Sharpe>=0.5, closed proxy DD<=8%.
  Choose max one cell per asset on development only; later holdout also
  requires positive multiplicity-conscious four-week bootstrap lower bound.

## Results: good/bad/unknown requires evidence

| CAT day | Negative-edge cells with sufficient sample | Insufficient | Positive but failed other gates | Qualified |
|---|---:|---:|---:|---:|
| Monday | 37 | 17 | 0 | 0 |
| Tuesday | 37 | 16 | 1 | 0 |
| Wednesday | 37 | 17 | 0 | 0 |
| Thursday | 36 | 18 | 0 | 0 |
| Friday | 36 | 18 | 0 | 0 |
| Saturday | 37 | 17 | 0 | 0 |
| Sunday | 38 | 16 | 0 | 0 |
| Total | 258 | 119 | 1 | 0 |

Tuesday ETH Keltner breakout: 75 episodes, +2.61% risk-capped compounded
closed proxy, PF1.200, Sharpe0.835, DD2.80%, win42.7%, positive days 13/26
(50%, below frozen 55% gate). It was not selected. No "best day" is validated;
the table counts dependent candidate diagnostics, not independent trials.
FX and gold broker calendar/weekday generalization not established.

Whole-period standalone/combined summaries: SMC+ORB had less-negative
results among combos; it was still negative for each asset. At 6 bps plus
funding BTC -1.97%, ETH -4.51%, XRP -7.09%; at 20 bps BTC -27.09%, ETH -24.31%,
XRP -29.54%. Higher-frequency SMC+CRT and SMC+channel screen failed too.
These are risk-capped compound proxies across many hypothetical episodes,
not comparable to actual account ROI. Adding correlated confirmations did
not solve gross edge or costs.

No cell qualified for later evaluation. Locked development receipt hash
bc5db53064fac544152be7d9f8c5902c6e26b1b764970188aee1b8bc02084f72.
Jan-Jun 2025 held-out files deliberately not fetched: no chosen identity.
Do not treat an unaccessed holdout as a negative or positive out-of-sample
result. No re-selection, promotion or orders. Source: [Binance public data
archive](https://github.com/binance/binance-public-data), exact checksums
and derived results in JSON companions.

## Verification and next decision

Focused tests verify causal family support and same session boundaries,
insufficient vs negative day classification, locked identity and threshold
recheck, and preforecast runtime rejection. Full regression 569 tests,
compile and dependencies checked; exact-head CI pending. The next useful
work is mechanism testing of lower-frequency cost-aware regime-adaptive
trade selection (or cautious abstention) and actual independent demo
account/fill and forward evidence, not force-testing every day until one
looks positive. Development return alone does not justify real deployment.

Reproduce with exact checked archives:
`python scripts/weekday_strategy_validation.py develop ARCHIVES DISCOVERY.json`;
then `python scripts/weekday_strategy_validation.py evaluate ARCHIVES
EVALUATION.json --discovery DISCOVERY.json --sha256 DISCOVERY_SHA`.
