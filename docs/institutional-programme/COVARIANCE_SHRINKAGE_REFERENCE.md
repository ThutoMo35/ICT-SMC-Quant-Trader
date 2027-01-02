# R6 — covariance estimation and conservative reference exposure

The existing portfolio covariance stress reports sample, diagonal,
fixed 25% diagonal shrinkage, positive-comovement scenarios and empirical
tail loss for fixed equal weights. It now also consumes the shared
`risk_advanced.covariance_shrinkage_review` diagnostic for data-driven
Ledoit–Wolf scaled-identity covariance, normalized from its ML n
denominator to the n-1 sample convention. This extension uses the already
optional sklearn dependency, preserves existing stress and risk gates,
reports matrix rank/condition explicitly (singular condition is null),
limits aligned input shape, rejects malformed/constant active risk
evidence, and distinguishes an unavailable optional dependency from
zero risk. Signed worst-alignment risk remains the sum of absolute
weights times individual sample volatility.

Shrinkage toward identity can lower projected risk for genuinely
duplicated paths and inflate it for hedged paths. Neither implies
diversification or a reason to increase exposure. The new
`adaptive_exposure.reference_volatility_scale` helper is an advisory
down-only reference fraction, bounded by the ordinary sample estimate
and the max of sample, fixed diagonal and Ledoit–Wolf projected risk.
Zero sample variance or unqualified active input does not establish
a safe cap. It is **not** a broker lot, margin, leverage or hard-risk
authorization. Current independent governor and autolot logic unchanged.
The fixed prior R5 year-block inference was refactored to reuse the
same shared block-basic interval routine; its exact prior evidence
reproduced with unchanged receipt.

## Frozen reference risk comparison

[Plan](../research/2026-12-31-covariance-shrinkage-plan.md) frozen
before evaluating covariance paths, actual 10:04:26 UTC. Same strictly
scoped previously-viewed USD-normalized H.10 reference file as R5,
SHA-256 `44da9e0922b8c2440cf080d08faaaefac4652f3cd23a71eaf7c59d10033cccaa`;
no later source dates or protected prospective/lockbox accessed, no
use of R5 candidate outcomes to choose basket/parameters. Predeclared
three static weights, two publication segments, fixed monthly dates,
10–17 calendar-day lag and 63 past daily changes, 15–26 subsequent
common daily changes. All 183/183 planned windows were complete, 16
calendar-year blocks, no inferred/filled observations. One paired
risk forecast comparison on indicative reference changes, not a
trade or true historical publication vintage. Variance loss is
`log(forecast) + observed_proxy/forecast` (QLIKE), lower better.

| Static basket | Sample mean QLIKE | 25% diagonal | Ledoit–Wolf | Sample minus LW mean | Simultaneous nominal lower |
|---|---:|---:|---:|---:|---:|
| Equal-long (shared USD) | -9.80908 | -9.77326 | -9.79233 | -.01676 | -.11214 |
| Fixed USD-neutral balanced | -11.14145 | -11.18859 | -11.19227 | +.05082 | -.04456 |
| AUD/NZD hedge | -11.18246 | -11.00395 | -11.14327 | -.03918 | -.13457 |

Average shrinkage coefficient .12869. All six sample-minus-alternative
nominal familywise lower bounds <=0 in the shared 5,000-year-block
bootstrap; no broad outperformance established. LW improves mean loss
for the balanced basket but is worse for the other two. No
automatic covariance-model switch, no retuning based on the reference
results. Mean absolute vol errors, underestimation counts, condition
diagnostics and complete comparisons are in the [summary JSON](../research/2026-12-31-covariance-shrinkage-development.json).

At the predeclared illustrative 0.5% daily volatility reference target,
the down-only envelope never raises reference exposure:

| Static basket | Sample target exceedances | Down-only exceedances | Windows additionally reduced |
|---|---:|---:|---:|
| Equal-long | 38 | 38 | 0 |
| Balanced | 4 | 4 | 0 |
| AUD/NZD hedge | 0 | 0 | 5 |

The shared USD exposure has greater observed target exceedance than
balanced reference weights on these windows, but neither estimator
guarantees volatility. The new envelope lowered five AUD/NZD reference
scales and no exceedance counts; this is not evidence it improves
profits or broker-level safety. Actual executable portfolio data and
independent forward validation remain required.

**Evidence:** plan SHA-256
`93ad1b1289f4dadfbb3f177cc5b9b39928bf70a9c4d2ad456442c4452e715ea0`;
full report SHA-256
`3dc7c4f70accde9302a5454b78ae881bb206953d1b42e09b016430981e90260c`;
receipt `408fade2d745faaaef9074c613e48acf228c887e8e846ad61849910848e9e1b0`.
The final code reproduced all frozen outcome records and the summary
exactly. Prior R5 receipt `4d563619a37a403158280867cc30a5a280a414ecb830a965e1d72dd4cf1c09e2`
unchanged. Source catalog receipt independently records the original
development data retrieval, not a historical availability timestamp.
No execution authority/model promotion.

Primary rationale: [Ledoit–Wolf covariance estimator](https://www.ledoit.net/ole1a.pdf),
[scikit-learn covariance API](https://scikit-learn.org/stable/modules/generated/sklearn.covariance.LedoitWolf.html),
[Patton volatility forecast comparison](https://scholars.duke.edu/publication/792433).
