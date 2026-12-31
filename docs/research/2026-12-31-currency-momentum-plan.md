# R5 — fixed currency-momentum / equal-risk reference control plan

Preregistered before reading new response or evaluating any path, 31 Dec 2026.
One bounded development reference benchmark, not a candidate approval,
not ICT/SMC M1, not a claim of an independently unseen sample. Prior
research used overlapping H.10 observations; do not reuse the 2019–2026
previous forward windows or the protected prospective or final lockbox.
Freeze these rules; do not tune this study based on its results.

Source: Federal Reserve H.10/FRED combined CSV for DEXUSEU, DEXUSUK,
DEXUSAL, DEXUSNZ, DEXJPUS, DEXSZUS, DEXCAUS, 1999-01-04–2018-12-31.
Official NY noon indicative reference marks, not executable bid/ask,
forwards, funding, carry or intraday OHLC. Explicit provenance raw SHA-256
and actual receipt time; reference dates not verified historical publication
timestamps. H.10 weekly publication was interrupted from May 22 2006 to
January 2009. Exclude the interruption entirely; separate segments
1999-01-04–2006-05-19 and 2009-02-02–2018-12-31. No interpolation, no
cross-segment training, no rates from later dates. Use 10 calendar days
minimum lag from latest observed reference date to entry as conservative
regular-week proxy, not proof of original first vintage or publication
availability. Observations do not represent orders.

Normalize seven non-USD currencies to units of USD per foreign currency
by inverting JPY/CHF/CAD quotes, using canonical pair parsing; calculate
USD factor exposure as negative sum of signed USD leg notionals.
Each arm zero USD net at entry, gross <=1 on unit hypothetical equity
before returns, same universe and calendar entry/exit opportunities.
The actual portfolio can drift after entry; no broker position/sizing.

Monthly reference episodes: fixed calendar entry 15th through 19th
(first all-seven positive common observation); first common observation
15th–19th next month exit. Planned entry months Jan 2000–Apr 2006,
Jan 2010–Nov 2018; no overlapping holding interval. Latest common signal
observation at least ten calendar days before entry, at most 17 days;
252 prior complete observations and no common history gap greater than
seven calendar days in this lookback; trailing 63 simple daily return
covariance through the signal. Incomplete windows explicitly logged,
never filled with zero. Costs assessed per closed hypothetical episode,
not daily interpolated returns.

Six frozen arms:
- Fast cross-sectional rank: 63-observation log appreciation, top two
  long +.25 each, bottom two short -.25 each.
- Slow rank: same using 252 observations.
- Hybrid rank: average of 63/252 ordinal ranks (midrank ties); same
  position counts, no arbitrary boundary tie-break (abstain).
- Directional slow time-series control: sign of each 252 return,
  demean the seven signs to neutralize common USD, normalize gross to
  one; all-equal signs abstain, not an independent trend vote.
- Reverse hybrid (fixed negative hybrid weights; ablation).
- Fixed balanced passive comparator: EUR and GBP +.25 each, JPY and
  CHF -.25 each. Chosen in advance, never selected from results.
If a rank boundary ties, retain abstention (zero position and cost);
do not drop that opportunity. Scale down active arms on every episode
to the minimum strictly-positive trailing sample standard deviation of
their portfolio simple returns (risk matching); never increase gross or
divide by an unqualified zero or nonfinite volatility. If an active arm
has invalid risk, exclude entire episode with reason. Equal ex-ante
volatility is not realized risk or actual USD net exposure guarantee.

Gross reference episode return is weighted USD-price change entry to
exit, with explicit non-executable round-trip notional haircut 12 bps
and adverse financing 1 bp/calendar-day, twice both for stress (24 bps,
2 bp/day), multiplied by actual scaled gross exposure. Cost assumption,
not broker spread/carry. Close and reopen every episode, regardless
of sign continuity; no martingale. Compute matched mean per all eligible
episodes, active win fraction, profit factor on equal-notional net values
(reuse existing performance metrics), compounded closed-episode max
drawdown/CDaR via existing drawdown diagnostics, no annualization on
irregular calendar/hiatus. Paired differences against fixed balanced
baseline plus hybrid-vs-reverse; use common calendar-year block
resampling seeded 17321, 5000 replicates, simultaneous max-centered
upper error basic 95% nominal lower bounds across all 12 (six contrasts
x two friction conditions), require >=100 complete episodes and >=10
calendar-year blocks; otherwise insufficient. Preserve all arms and
missing epochs, no optimization or qualification. Any encouraging result
requires independent executable bid/ask, actual carry/funding and
prospective evidence; no promotion/route.

Primary sources: [Federal Reserve H.10 release and methodology](https://www.federalreserve.gov/releases/H10/),
[BIS Currency Momentum Strategies](https://www.bis.org/publications/working-paper-366-currency-momentum-strategies),
[AQR Time Series Momentum](https://www.aqr.com/insights/research/journal-article/time-series-momentum).
