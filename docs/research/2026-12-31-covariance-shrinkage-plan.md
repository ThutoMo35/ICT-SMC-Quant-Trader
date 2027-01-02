# R6 — fixed matched variance forecasting / down-only risk diagnostic

Preregistered 31 Dec 2026 before covariance evaluation. One new risk
forecast hypothesis using the already-scoped, previously viewed R5 H.10
reference CSV SHA-256
`44da9e0922b8c2440cf080d08faaaefac4652f3cd23a71eaf7c59d10033cccaa`.
No R5 strategy weights, candidate performance or outcome-driven
parameter search; no use of the 2019+ forward period, protected
prospective observations, or final holdout. Daily USD-normalized
indicative reference rates only, not tradable quotes/returns or
verified point-in-time publication vintages. This is not a new
trading signal or account position sizing engine.

Use the existing R5 fixed monthly decision-date grid Jan 2000–Apr
2006 and Jan 2010–Nov 2018 (183 planned windows) and common dates
15th–19th entry and next month 15th–19th exit. No overlap or
interpolation; exclude if missing entry/exit, lag signal reference
not 10–17 calendar days before entry, trailing 63 complete daily
changes or future 15–26 complete common daily changes missing, gap
>7 calendar days, or a publication-segment crossing. No use of
future values in fit or scale. Use trailing 63 USD-normalized
simple daily changes ending at the lagged signal date, demeaned.
Target outcome is sample variance (ddof=1) of corresponding fixed
basket daily changes from entry to exit, not a realized intraday
volatility estimator, market fill or PnL.

Three predeclared USD-reference baskets, each gross 1 at unscaled
unit exposure: equal-long seven (explicit shared short USD exposure),
fixed EUR/GBP +.25 each versus JPY/CHF -.25 each (USD-neutral),
and AUD +.5 versus NZD -.5 (USD-neutral correlated pair hedge).
All three evaluated on the same complete calendar grid. No
candidate-dependent dropping or portfolio weight optimization.

Forecast methods, fit only on input window: ordinary sample
covariance (ddof=1), existing 25% shrinkage of sample toward its
diagonal (same marginal variances), and Ledoit–Wolf data-driven
scaled-identity shrinkage using existing optional sklearn, convert
its ML-n denominator to n-1 for consistent scale comparison.
Report sample/shrinkage matrix rank/condition and scalar projected
variance, signed worst-alignment stress separately (sum absolute
weights times marginal sample SD). No inversion necessary.
No epsilon-imputed variance: if any active path is constant,
ordinary projected variance zero or nonfinite estimate, whole
window is unavailable for predictive comparison.

Primary matched loss QLIKE = log(forecast variance) + future proxy
variance / forecast variance; lower is better. Secondary mean
absolute projected volatility error and underestimation counts.
Compare sample-minus-Ledoit–Wolf and sample-minus-fixed diagonal
loss for all 3 baskets simultaneously (six comparisons, 5000 shared
calendar-year block draws, seed 17321, nominal one-sided 95% basic
max-centered lower bounds, at least 100 windows and 10 calendar
year blocks). Descriptive only, no independent model qualification.

Down-only reference risk diagnostic: fixed illustrative daily
volatility target 0.5%; sample-only cap min(1,target/sample SD),
conservative cap min(sample-only, 1,target/max(sample, fixed-
diagonal, Ledoit–Wolf SD)). If unqualified, abstain rather than
infer a safe cap. Never raise gross or treat a lower estimated risk
as increased trade authority. Report number of reduced caps, mean
scale, target exceedances and observed scaled future vol on same
windows, not strategy performance. Signed worst-alignment stress
and independent risk governor remain unchanged. No broker, order,
deployment, margin, account, or sizing changes.

Primary references: [Ledoit & Wolf (2004)](https://www.ledoit.net/ole1a.pdf),
[scikit-learn LedoitWolf](https://scikit-learn.org/stable/modules/generated/sklearn.covariance.LedoitWolf.html),
[Patton (2011)](https://scholars.duke.edu/publication/792433).
