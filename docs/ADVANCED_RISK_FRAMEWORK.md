# Advanced Risk Framework

This module extends the existing trade-level metrics with portfolio-return,
tail-risk, drawdown, VaR model-validation, position-sizing and stress diagnostics.

## Metrics and statistical methods

- **Historical VaR**: empirical loss quantile at a stated confidence level.
- **Historical Expected Shortfall (ES/CVaR)**: average of the worst `ceil((1-confidence)*n)` observed losses; the implementation floors reported loss magnitudes at zero. It is a tail average, not a guaranteed worst-case bound.
- **Sharpe ratio**: mean excess periodic return divided by sample standard
  deviation, annualized by square-root-of-periods scaling.
- **Sortino ratio**: mean return above a minimum acceptable return divided by
  downside deviation, with the same annualization convention.
- **Maximum drawdown and duration**: peak-to-trough loss and longest consecutive
  period below a previous wealth peak.
- **Calmar ratio**: annualized compounded return divided by maximum drawdown.
- **Ulcer index**: root-mean-square percentage drawdown.
- **Kupiec unconditional coverage LR test**: tests whether VaR breach frequency
  matches the nominal tail probability.
- **Christoffersen independence LR test**: tests first-order clustering of
  breach indicators. Conditional coverage combines unconditional coverage and
  independence statistics.
- **Fractional Kelly**: estimates an optimal fraction from win probability and
  payoff ratio, then applies a fractional multiplier and hard allocation cap.
- **Explicit weighted stress shocks**: applies user-supplied asset shocks to
  long-only portfolio weights.

## Interpretation and limitations

These are statistical estimators and model diagnostics, not market theorems
that guarantee returns or prevent losses. VaR/ES are only as representative as
the historical sample; historical ES can understate unprecedented tail events.
Kupiec and Christoffersen tests are asymptotic likelihood-ratio tests and can
have weak power or unreliable p-values in short samples, particularly with
few breaches or sparse transition counts. The independence test addresses
first-order clustering only; it does not prove independence at all lags.

Sharpe, Sortino and Calmar comparisons require consistent return frequency,
risk-free assumptions, fees and leverage treatment. Square-root annualization
assumes conditions that may fail under serial correlation and changing regimes.
Kelly sizing is highly sensitive to estimated win rate and payoff ratio;
fractional Kelly and a hard cap reduce exposure but do not make estimates safe.
The stress function does not infer correlations, liquidity, leverage, margin,
nonlinear derivatives exposure or cross-asset contagion.

## Safety boundary

This module is research and risk analytics only. It contains no broker or order
API and does not authorize trading. The independent hard risk governor remains
the only execution-authorization authority and must independently enforce
instrument limits, leverage, concentration, liquidity, margin, daily loss,
drawdown, stale-data, duplicate-order and emergency-stop controls. A passing
statistical test is not permission to trade.

## Validation required before use

1. Verify metrics against independently calculated reference fixtures.
2. Test VaR/ES on sufficiently large, point-in-time out-of-sample samples.
3. Use rolling and regime-conditioned coverage analysis; do not tune on the
   same period used for final evaluation.
4. Add multi-period and stressed liquidity/margin scenarios.
5. Validate with broker-specific contract specifications and actual costs.
6. Preserve raw observations, data provenance, metric version and evaluation
   timestamps for every report.

### Strict closed-replay scorecard (v0.3.16)

New evaluations preserve the original closure-proxy equity basis and add
explicit profit-factor status (`FINITE`, `NO_LOSSES`, `NO_WINS_OR_LOSSES`,
`NO_TRADES`), breakeven count and `closed_trade_cdar_95`. CDaR is the
fractionally weighted worst 5% mass of chronological closure-point
drawdowns, computed by the existing shared drawdown diagnostic. It is
a positive fraction, not an annualized return, account drawdown, or
Monte Carlo percentile. The scorecard exposes its observation count and
status; fewer than 20 or more than 5,000 closures reports null (no
invented value and no silent subsampling). The 10,000-path sequence
stress tool remains separately invoked.

Return series, thresholds and annualization now reject nonnumeric,
Boolean, nonfinite or unrepresentable inputs. Annualization is a positive
integer count; paths that overflow or underflow to nonpositive wealth
fail validation. Short replay windows do not internally extrapolate
annualized returns that will not be displayed. Existing thresholds,
protected scanner, order logic and historical receipts are unchanged.
These diagnostics neither authorize execution nor establish profitability.
