# Portfolio diversity, account heat and strategy health

This increment adapts selected portfolio-management ideas commonly associated
with Algory: actual return-correlation analysis, combined account heat, and
ongoing strategy-health checks. It is an independent implementation, not a
copy of Algory's product, scoring system, strategy generator or UI.

## Diversity diagnostics

`portfolio_diversity` computes pairwise Pearson correlations from shared
timestamped periodic net returns. It does not fill missing periods with zero.
Pairs with fewer than the configured minimum aligned observations are unknown.
The report also includes instrument, timeframe and archetype concentration
(Herfindahl-Hirschman Index), warnings for high absolute correlations, and an
explicit five-axis diagnostic score when evidence is sufficient.

The score is not a profitability prediction or an execution gate. Correlation
is regime-dependent; descriptor diversity is only a proxy. Review full pairwise
matrices and out-of-sample returns, not the grade alone.

## Account heat

`account_heat` sums the stop-defined risk amount across every open position,
then divides by account equity. It breaks risk down by strategy and instrument
and flags multiple positions on the same instrument. It is a conservative
simultaneous-stop scenario, not a guarantee: gaps, slippage, liquidity,
correlated exposure and stop execution can make realized losses larger.
It never authorizes or blocks an order. The independent hard risk governor
remains authoritative and must independently enforce its configured limits.

## Strategy health

`strategy_health` compares baseline and recent net-R expectancy. It requires
a minimum recent sample before issuing a verdict and flags insufficient data,
weakening expectancy or negative recent expectancy. This is a review signal
only: no automatic pruning, rotation, disabling, resizing or baseline changes.

## Data requirements

- Strategy return series must use the same cadence, timezone convention and
  cost treatment; timestamps must be canonical sortable UTC ISO-8601 strings.
- Returns should be net of known commissions, spread, slippage, swap and
  funding. Unknown costs must remain marked unknown upstream.
- Use actual realized strategy-level equity/return series, not labels, to infer
  correlation. Do not synthesize missing returns as zero.
- Health comparisons need a stable baseline and recent chronological sample;
  use walk-forward windows and report sample sizes.
- All analytics are descriptive, read-only and subordinate to existing ICT/SMC
  entry gates and the independent hard risk governor.

## Status

This is a pure analytics layer with unit tests. It is not yet wired to live or
demo broker position snapshots or strategy-attributed periodic equity curves.
No broker connections, live orders, deployment or account settings are touched.
