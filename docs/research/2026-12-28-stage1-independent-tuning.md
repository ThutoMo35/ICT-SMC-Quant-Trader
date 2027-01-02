# Stage 1: independent bounded model tuning

## Protocol
One protected 1H BTCUSDT scanner opportunity stream, fixed 1.5 ATR stop,
2R target, conservative stop-first intrabar OHLC and adverse gap treatment,
fixed <=0.5% nominal stop-risk and <=1x notional, 20bps cost stress plus
actual archived adverse funding for net-positive labels. Existing causal
features and protected replay reused verbatim; no portfolio, order, risk,
entry or threshold optimization. No net PnL selected the model.

Six predeclared trials: logistic C .1/1.0; random forest depths 3/5,
100 trees, minimum leaf 20; MLP widths 8/16, 40 iterations, alpha .01.
All use one fit thread, fixed random seeds, fixed batch <=64; resource
preflight on each fit. The MLP hit iteration limits; do not interpret
this as converged neural optimization. Three expanding chronological
development folds May-Jun, Jul-Aug, Sep-Oct; 24h gap before each fold;
training labels must resolve before that gap. Standardization fitted
only on training. Choose one configuration per family by weighted
out-of-fold log-loss, requiring also pooled Brier improvement and both
scores better than the training-prior control in >=2/3 folds.

Calendar-month lockbox: Jan-Oct 2020 development, Nov-Dec 2020 historical
holdout (61/366 days, 16.67%, at least the requested 15%; monthly archives
cannot be split without accessing the final archive). Exact selected
family and receipt digest recorded before retrieving those archives:
`b460bb8dc3b6e084cae04d126e2279079bd26ac62a02036b0ca09f3ac4c90c7f`.
Protocol/source fingerprint: `47a2e12b80414b0137eea1275a7632b113d8889f19eb4ac90b8fd03f726d6447`.
20 development and four holdout ZIPs SHA-256 checked against venue
checksums; independent of prior exact 2021/2022/2023 experiments, not
claimed globally unseen or prospective. Source and environment versions
are in the sealed [development receipt](2026-12-28-stage1-development.json).

## Result
Jan-Oct 7,320 H1 bars, 915 funding events, 939 matched examples. Validation
fold sizes 193/190/204, purged training sizes 347/542/731. Both score
controls below must improve; all values on raw probabilities, no tuning
on final historical outcomes.

| Trial | OOF log-loss | OOF Brier | folds improving both |
|---|---:|---:|---:|
| Logistic .1 | .664297 | .235643 | 1/3 |
| Logistic 1 | .664979 | .235900 | 1/3 |
| RF depth 3 | .665762 | .236374 | 2/3 |
| RF depth 5 | .667831 | .237296 | 2/3 |
| MLP width 8 | .664977 | .236146 | 1/3 |
| MLP width 16 | .666481 | .236698 | 1/3 |
| Training-prior control | .665838 | .236458 | — |

Only selection-frozen RF depth 3 qualified to unlock Nov-Dec 2020.
Final 1,464 bars, 183 funding events, 164 matched examples. Log-loss
.666870 vs .687883 prior (3.05% reduction); Brier .237215 vs .247312
(4.08% reduction). This passes the specified *Stage 1 predictive
diagnostic*, not profitability. At the unchanged .65 action threshold
it accepted zero opportunities. Protected baseline incurred -4.78%
closed compounded proxy, PF .887, win rate 43.29%, Sharpe -1.595,
closed trade drawdown 11.38% at 20bps plus funding stress. Do not promote
or lower threshold on the holdout. No executable quotes or broker fills.

The initial evaluation computed the frozen metrics but failed serializing
a NumPy boolean. An identical deterministic evaluation with the same
fingerprint, archive receipts and parameter selection repeated only to
recover the JSON report; no adjustment to decisions or tuning. See
[holdout JSON](2026-12-28-stage1-holdout.json). Initial development
scoring typo and fixed-batch clarification were corrected before selecting
or opening the holdout; no changed trial search bounds or gate.

The stage-1 result is one model/asset historical experiment, not all
catalogued models trained or universal FX profitability. Next run
distinct protected PD/OTE matched-entry testing and independent adaptive
regime logic; preserve existing hard risk and no-martingale, demo-only
governor. No Stage 2 promotion until useful repeated predictive and
net expectancy evidence; no live orders.

The exact historical protocol code is preserved in commit [ce3ddab1](https://github.com/ThutoMo35/ICT-SMC-Quant-Trader/commit/ce3ddab151538d4a90e82db0b9db67ef131fb317).
The next revision repairs NumPy scalar serialization; this necessarily
changes the source fingerprint, so a new run requires its own development
receipt. For reproducing this historical report, check out the frozen
commit and use the same evaluated archives, receipt and versions; convert
the returned scalar with `json.dump(result, stream, default=lambda x:x.item())`.
No parameter search or historical threshold adjustment was made after unlock.
