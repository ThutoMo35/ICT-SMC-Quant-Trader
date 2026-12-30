# D4.5 – Correlation-adjusted forecast error breadth

Version 0.3.21 extends the existing, non-routing `model_pool_review` in
`mirror_descent.py`. Its caller, the governed UnifiedRuntime, already checks
the exact instrument, venue, side, horizon and model versions and rejects
overlapping/unresolved history. The new canonical signal diagnostic consumes
the same aligned gross-basis prediction minus realized-outcome residuals,
not returns or broker P&L. It is not a new model pool or a portfolio allocator.

For N measurable equal-weight standardized residual streams, the descriptive
redundancy measure is N/(1+(N-1)*mean absolute off-diagonal Pearson
correlation). It lies in [1,N]; unlike a signed-correlation variance
equivalent it treats inverted duplicates as redundant as well as identical
duplicates. Correlation does not establish independence, predictive skill,
causation, or a portfolio Sharpe ratio. It is a conservative diagnostic,
not a statistic with a calibrated confidence level.

At least 30 matched observations, no more than 512 rows or 128 model
columns. Constant or numerically constant streams have unidentified
correlation: the full-pool effective breadth is null with explicit status.
The separately labeled measurable subset may be reported, but never used
as the full-pool number. No missing-value or independence imputation.
Numeric bounds constrain unsupported extreme gross-bps observations.

The exact model columns, first-half selection and second-half evaluation
are kept separate. A frozen selection-half representative list is used for
the selected-pool diagnostic on both halves. Evaluation breadth does not
change clustering, weights, gross-forecast or risk permissions. The
existing prequential adaptive-weight review remains unchanged; this
diagnostic uses **equal** standardized column weights, not hindsight final
Hedge weights.

Deterministic test: 100 exactly equicorrelated (rho=.10) Walsh residuals
give 9.1743 effective streams, versus 100 orthogonal streams. Duplicate and
inverse duplicates give one. The existing 120-stream synthetic model-pool
fixture is additionally checked for redundancy and selection/evaluation
separation. No actual financial-model sample is implied by a fixture.
Real independent, net-cost-adjusted strategy returns and portfolio stress
remain a separate later qualification gate. No order or promotion authority.
