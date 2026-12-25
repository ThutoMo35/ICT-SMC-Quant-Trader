# Portfolio analytics

## Scope

The internal `ict_smc_quant.portfolio_metrics` module adds portfolio-level
analytics without changing the protected ICT/SMC scanner, forecast baselines,
trade planner, broker adapters, or hard risk governor. It exposes calculations
only; it has no order or account-control methods.

## Metrics

### Portfolio equity time series
- Total return, net profit and CAGR.
- Annualized volatility, Sharpe and Sortino ratios.
- Absolute and percentage maximum drawdown, Calmar ratio and Ulcer Index.
- Positive/negative observation-period counts.

Equity marks must be positive, UTC-aware, unique and equally spaced within 1%.
The caller selects `periods_per_year` for the observation cadence. Sharpe and
Sortino use simple periodic returns and the supplied annual risk-free rate.
CAGR uses actual elapsed calendar time. Ratios are undefined (`None`) when
their denominator is zero; they are not coerced to zero.

### Synchronized portfolio exposure
- Aggregated equity, balance, gross/net notional exposure and leverage.
- Margin utilization and open-risk percentage of equity.
- Account equity, instrument and strategy concentration using HHI.
- Coverage counts for instrument and strategy attribution.

Account marks must have an identical UTC timestamp, unique account IDs and one
reporting currency. Mixed currencies are rejected: callers must first perform
explicit, timestamped FX conversion and preserve the FX source/rate provenance.
Missing exposure attribution remains unavailable (`None`), not zero.

## Data and interpretation controls

- Use broker-reconciled equity marks, not trade-only P&L, where available.
- Include deposits, withdrawals, fees, funding and realized/unrealized P&L in
  the upstream equity series consistently. For performance returns, use
  time-weighted returns or flow-adjusted equity marks when external cash flows
  occur; otherwise deposits/withdrawals distort return metrics.
- Align account snapshots to a common UTC observation time. Do not sum
  asynchronous account marks.
- Notional exposure, margin usage and stop-defined open risk are separate
  quantities. Never substitute one for another.
- HHI is a concentration diagnostic, not a diversification guarantee.
- Metrics are descriptive analytics, not trade signals or risk authorization.
  The independent hard risk governor remains the sole execution authority.

## Current integration status

This increment is a pure calculation layer with unit tests. The existing
telemetry schema currently persists equity, balance, free margin and leverage,
but does not yet persist synchronized gross/net position exposure, margin used,
open risk, or reliable instrument/strategy notional attribution. Therefore
live/demo portfolio exposure reporting is not yet wired to the broker manager.
The next increment is read-only snapshot enrichment and reconciliation, with
explicit account/currency/time alignment and no order APIs.
