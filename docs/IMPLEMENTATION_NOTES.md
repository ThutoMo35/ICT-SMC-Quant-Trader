# Forecast and deterministic scanner foundation

## Scope
This branch adds immutable UTC-aware market, forecast and setup contracts;
naive random-walk and historical-mean return baselines; EWMA volatility and
empirical return quantiles; deterministic rolling-range IRL/ERL sweeps,
three-candle FVG, BOS and displacement/CISD-proxy detection; walk-forward
historical replay; unit tests; and GitHub Actions CI.

## Safety boundaries
This package has no broker client, order submission, account authentication,
risk-policy mutation or live-trading capability. Scanner output is a candidate
with an evidence score, not an estimated win probability or order instruction.
Forecast models are benchmarks only and do not authorize demo or live decisions.

## Data assumptions
- Input bars must be closed, strictly chronological and UTC timestamped.
- Each scanner and forecast invocation accepts one instrument, venue and
  timeframe series.
- Event time and receipt time are both retained. A forecast cannot be issued
  before its latest input bar was received.
- Volume semantics distinguish tick, exchange-traded and unknown. Exchange
  traded volume receives a larger evidence contribution than tick volume;
  unknown volume receives none.
- Forecast cutoff is the last market event timestamp; a separate receipt
  cutoff records when that observation became available.
- Forecast IDs and setup IDs are deterministic for identical inputs and rules.

## Deterministic rules
- ERL: a current bar sweeps the outer rolling-range high/low and closes back
  inside that boundary.
- IRL: a current bar sweeps the nested shorter rolling-range high/low and
  closes back inside, without also qualifying as an ERL sweep.
- The shorter internal range is a documented computational convention; it is
  not asserted to be the only or universal ICT definition of IRL/ERL.
- FVG: current bar low exceeds the high two bars earlier (bullish), or current
  high is below the low two bars earlier (bearish).
- BOS: current close breaks the prior rolling high/low.
- CISD proxy: a displacement candle closes beyond the previous candle's
  opposite extreme. This is a narrow mechanical proxy, not a complete
  discretionary ICT definition.
- Score components are explicit evidence contributions. Regime and execution
  components remain zero until those inputs are actually measured. The score
  is not a win probability.

## Validation history
- Initial CI compile and package installation passed; the first unit-test run
  exposed a fixture that unintentionally created valid sweeps. The fixture was
  corrected and a direct ERL sweep assertion was added.
- The corrected baseline branch CI passed compile and unit tests. Subsequent
  hardening added event/receipt cutoff validation, stable forecast IDs,
  immutable metadata/evidence mappings and explicit IRL/ERL classification;
  these changes require the latest CI run before promotion.
- Tests use synthetic fixtures, not licensed market data. No empirical
  performance or profitability claim is made.

## Known limitations
- Quantile square-root horizon scaling is a transparent approximation, not a
  calibrated multi-step return distribution.
- EWMA volatility uses squared returns and does not model leverage effects.
- Historical-mean forecasts assume the supplied return sample is relevant.
- IRL/ERL are nested rolling-range proxies; discretionary dealing-range
  construction and higher-timeframe context are not implemented.
- CISD is a mechanical proxy. Full CHoCH state, order-block provenance,
  session killzones, bid/ask delta and multi-timeframe confluence remain open.
- No historical market dataset was supplied, so empirical market replay,
  probability calibration and predictive-edge analysis remain outstanding.

## Static security and architecture review
- Runtime package currently has no third-party runtime dependencies.
- No broker credentials, API keys, account endpoints or order-submission
  methods are present.
- Workflow actions are pinned to reviewed commit SHAs.
- This is not a complete application security audit: no deployed service,
  secrets handling, tenant isolation, database, API, UI or broker adapter exists
  in this repository baseline to assess.

## Next gates
1. Confirm the latest CI run passes.
2. Add licensed historical candle fixtures with source provenance.
3. Add CHoCH state, discretionary range construction and session-aware rules.
4. Add calibrated probability models and proper forecast scoring.
5. Benchmark ML challengers using purged/embargoed walk-forward splits.
6. Integrate with a shared attribution database and independent risk governor.
7. Require explicit approval before any demo recommendation is enabled.
