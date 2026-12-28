# Supply and demand in the M15 paper runtime

Open **Market charts** and select a local JSON snapshot. The viewer accepts the output of the command below or a JSON-serialized runtime result containing `technical.supply_demand`. It operates offline after the page loads. It does not poll a broker. The stored as-of time describes the historical window.

## Reproduce a marked EUR/USD chart

From the repository root after installing the project, download the [9 May 2014 OANDA minute quote archive](https://github.com/QuantConnect/Lean/blob/master/Data/forex/oanda/minute/eurusd/20140509_quote.zip) without renaming its contents. Run

    python scripts/lean_zone_snapshot.py 20140509_quote.zip --segment 5 --cost-bps 2 > eurusd.json

Open eurusd.json in Market charts. For a broken level, repeat with [13 May](https://github.com/QuantConnect/Lean/blob/master/Data/forex/oanda/minute/eurusd/20140513_quote.zip) and segment 6. The segment number starts at zero. The script defaults to the last contiguous segment, which may be too short to detect any zones. Two basis points is an illustrative round-trip allowance. Input is bid OHLC, never evidence of executable fills. Receipt is assumed at bar close in this historical illustration.

## What counts as a zone

These thresholds are engineering hypotheses, without empirical calibration. They do not represent observable institutional orders.

1. Take the full high–low interval of one opposing or neutral base candle. Require positive width at most the mean of the previous 14 true ranges. Compute true range against the preceding close.
2. Require the departure to open inside the base and move at least 1.25 times that volatility scale from open to close. A close above all six preceding highs confirms demand. A close below all six preceding lows confirms supply.
3. Record the first availability after the confirming close and receipt of all formation data. Never count the departure as a retest. A visit starts when the candle range intersects the zone after being outside. A touch closing away on the departure side is a rejection. Consecutive overlapping bars count as one visit. Rejection describes the last contact, not a trade outcome.
4. A close through the far edge breaks the zone permanently, even if price later reverses. Wicks alone do not break it. Expire after 64 subsequent bars. Stale snapshots disable validity. Analyse up to 112 bars including warmup. The chart is a snapshot of final states, not a point-in-time signal history. Recompute on every prefix for replay.
5. Compare distance to the nearest edge with a supplied cost allowance. Positive space does not predict price movement. Relative volume is reported only for consistently labelled, positive exchange volume. Tick counts cannot establish order flow.

The existing scanner and independent risk book retain their roles. The detector cannot authorize orders or change size. No additional votes are assigned to overlapping FVG and zone evidence.

## Historical check

[LEAN quote format](https://github.com/QuantConnect/Lean/blob/master/Data/forex/readme.md) and [OANDA data timezone](https://github.com/QuantConnect/Lean/blob/master/Data/market-hours/market-hours-database.json). Nine EUR/USD days in May 2014 (5–9, 12–15), 663 complete M15 candles, 292 eligible departure bars after restarting warmup at each gap. Exclude incomplete 15-minute buckets. These samples contain no confirmed demand and two confirmed supply regions.

| Available UTC | Supply range | Departure in ATR | Last snapshot UTC | State |
|---|---|---:|---|---|
| May 9 11:00 | 1.38104–1.38118 | 1.939 | May 9 21:00 | Fresh, zero visits |
| May 13 11:15 | 1.37066–1.37145 | 1.306 | May 13 18:30 | Broken, one visit |

### Second-feed check

Use the same filenames from [LEAN FXCM](https://github.com/QuantConnect/Lean/tree/master/Data/forex/fxcm/minute/eurusd) with `--venue fxcm --segment 0` for the three examples. The files themselves do not identify the provider. Select the correct venue because FXCM uses fixed UTC−05 in this dataset while OANDA uses UTC. The same nine source dates yield 754 complete candles and 359 eligible departure bars. The UTC coverage differs at day boundaries.

| FXCM confirmation UTC | Supply | Comparison |
|---|---|---|
| May 9 11:00 | 1.38106–1.38121 | Same minute, fresh. Edges differ by 0.2 and 0.3 pips. |
| May 12 10:30 | 1.37653–1.37682 | Broken. No OANDA detection in the screened sample. |
| May 13 11:15 | 1.37071–1.37150 | Same minute, broken. Both edges differ by 0.5 pips. |

Two providers observing the same market are not independent trials. Missing minutes and price differences can change qualification. Do not pool the counts to estimate a win rate.

No profitability inference is possible. Demand is covered by mirrored synthetic tests. Run `python -m pytest -q tests/test_supply_demand.py tests/test_unified_runtime.py`.

## Study library and hypotheses

| Source | Application and evidence required |
|---|---|
| Michael Halls-Moore, [QSForex position accounting](https://github.com/mhallsmoore/qsforex/blob/master/portfolio/position.py) | Study buying at ask and selling at bid. Compare to our simulator with widening spreads, asymmetric costs and currency conversion. No imported execution code. |
| [QuantConnect LEAN](https://github.com/QuantConnect/Lean/tree/master/Data/forex) | The included importer reads the OANDA minute quote format. Use separate bid and ask for future fill studies. |
| Carol Osler, [intraday FX levels](https://www.newyorkfed.org/research/epr/00v06n2/0007osle.html) | Test first touches against matched random levels in the same pair, session and volatility band. Her study concerns supplied levels, not this detector. |
| Richard Wyckoff, [supply, demand and effort versus result](https://chartschool.stockcharts.com/table-of-contents/market-analysis/wyckoff-analysis-articles/the-wyckoff-method-a-tutorial) | The snapshot pairs displacement with relative traded volume when available. Test weak displacement on high volume separately. Do not infer hidden liquidity. |
| Charles Dow, William Hamilton and Robert Rhea, [confirmation](https://chartschool.stockcharts.com/table-of-contents/market-analysis/dow-theory) | Compare M15 rejection with the last completed H1 trend. This is an FX adaptation of confirmation across averages. |
| Albert Kyle, [price impact](https://people.hec.edu/lovo/wp-content/uploads/sites/28/2019/03/Continuous-auctions-and-insider-trading.pdf) | Estimate price response to signed flow only with suitable trade data. OHLC and quote counts are insufficient. |
| Harry Markowitz, [portfolio selection](https://www.nobelprize.org/uploads/2018/06/markowitz-lecture.pdf) | Measure combined risk of correlated USD positions. Stress correlation changes before approving any portfolio limit. |
| William Sharpe and John Lintner, [CAPM discussion by Eugene Fama](https://www.nobelprize.org/uploads/2018/06/fama-lecture.pdf) | Use factor exposure as a diagnostic. Test whether apparent FX performance is explained by a common dollar factor. This is an adaptation, not equity CAPM applied literally. |
| Benjamin Graham and Warren Buffett, [margin of safety](https://www.berkshirehathaway.com/letters/1990.html) | Compare expected room with spread, slippage and uncertainty. The existing conservative model estimate already subtracts uncertainty and cost. Physical distance is distinct from expected edge. |
| Buffett, [circle of competence](https://www.berkshirehathaway.com/letters/1996.html) | Record which pair/session combinations have enough independent, held-out evidence. Treat sparse groups as unknown. |
| Buffett, [owner earnings](https://www.berkshirehathaway.com/letters/1986.html) and [intrinsic value](https://www.berkshirehathaway.com/letters/1992.html) | Reserve cash-flow valuation for businesses. A currency pair has no corporate owner earnings. |

Next comparison should hold entries, costs and sizing fixed across baseline, first-retest and rejection-confirmed variants. Separate discovery and evaluation dates. Report sample size, missed opportunities, net expectancy, adverse excursions and drawdown by pair, direction and session. Retire a filter if it fails on unseen data.
