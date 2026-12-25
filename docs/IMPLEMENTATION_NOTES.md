# Forecast and deterministic scanner foundation

## Scope
This branch adds immutable UTC-aware market, forecast and setup contracts;
naive random-walk and historical-mean return baselines; EWMA volatility and
empirical return quantiles; deterministic rolling-range liquidity sweep,
three-candle FVG, BOS and displacement/CISD-proxy detection; walk-forward
historical replay; unit tests; and GitHub Actions CI.

## Safety boundaries
This package has no broker client, order submission, account authentication,
risk-policy mutation or live-trading capability. Scanner output is a candidate
with an evidence score, not an estimated win probability or order instruction.
Forecast models are benchmarks only and do not authorize demo or live decisions.

## Data assumptions
- Input bars must be closed, strictly chronological and UTC timestamped.
- Each scanner invocation accepts one instrument, venue and timeframe series.
- Volume semantics distinguish tick, exchange-traded and unknown. Unknown
  volume semantics receive no volume evidence bonus.
- Event timestamp is market time; received_at records ingestion time.
- Forecast cutoff is the last input bar timestamp and cannot exceed issue time.

## Deterministic rules
- Liquidity sweep: current bar takes a rolling prior high/low and closes back
  inside that prior range.
- FVG: current bar low exceeds the high two bars earlier (bullish), or current
  high is below the low two bars earlier (bearish).
- BOS: current close breaks the prior rolling high/low.
- CISD proxy: a displacement candle closes beyond the previous candle's
  opposite extreme. This is a narrow mechanical proxy, not a complete
  discretionary ICT definition.
- IRL/ERL classification, full CHoCH state, order-block provenance, session
  killzones, bid/ask delta and multi-timeframe confluence remain follow-on work.

## Known limitations
- Quantile square-root horizon scaling is a transparent approximation, not a
  calibrated multi-step return distribution.
- EWMA volatility uses squared returns and does not model leverage effects.
- Historical-mean forecasts assume the supplied return sample is relevant.
- No claim of predictive edge or profitability is made.
- Tests use deterministic synthetic fixtures, not market-data validation.
- No historical market dataset was supplied, so no empirical replay results
  can be reported from this branch alone.

## Test history
The first CI run exposed an incorrect warm-up test expectation: its synthetic
rising candles formed valid rolling-high sweeps. The test was corrected to use
a sample shorter than the required warm-up and a separate sweep-detection
assertion was added. The corrected revision must pass CI before promotion.

## Next gates
1. Run CI and fix failures.
2. Add real historical candle fixtures with source licensing and provenance.
3. Add explicit IRL/ERL range model, CHoCH state and session-aware rules.
4. Add calibrated probability models and proper forecast scoring.
5. Benchmark ML challengers using purged/embargoed walk-forward splits.
6. Require independent risk-governor approval before any demo recommendation.
