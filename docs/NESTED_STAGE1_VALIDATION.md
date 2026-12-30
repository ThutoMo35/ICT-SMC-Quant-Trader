# Nested independent model validation, v0.3.15

The earlier Stage 1 tuning and historical receipts are unchanged. This extension
uses the existing protected H1 scanner and net-positive 20 bps/funding proxy
labels, model catalogue, resource guard and chronology contract. Its purpose
is to distinguish parameter selection from the evidence used to evaluate that
selection.

* Predeclare between two and four non-overlapping chronological outer windows.
  For each outer window, predeclare three inner chronological validation
  windows entirely before the outer training embargo. Only development rows
  are accepted; a training label must resolve strictly before the boundary
  minus embargo. Only resolved validation labels within each window are
  scored. Fit scalers and estimators only on that window's training rows.
* Independent candidates: logistic C 0.1/1.0, forest depths 3/5, MLP hidden
  widths 8/16. Existing one-thread catalogue models use a fixed seed. The
  MLP uses its fixed 40 iterations and fixed 64-sample batch; a reported
  convergence failure is **not** a qualified model. No sizing, strategy,
  threshold, risk, portfolio or execution parameter is optimized.
* Select within each family using the lowest inner weighted log loss among
  converged candidates that also beat the training prior on weighted Brier
  score and improve both scores in at least two of three inner folds.
  If none qualifies, abstain for that family and outer window. Refit only
  the selected configuration on strictly matured past outer training rows,
  then produce and score outer predictions once. Outer scores **never**
  select a final hyperparameter or authorize a model. Subsequent chronological
  training can legitimately include earlier matured outer observations.
* Persist exact independent trial diagnostics, per-fold training/validation
  digests and cutoffs, local model weight fingerprints and per-observation
  OOF predictions with sample and model identity. Compare scores against
  the training prior on the exact same outer samples. Diagnostic pass
  requires coverage of all predeclared outer windows, improvement on both
  pooled scores, and improvement on both metrics in at least two-thirds of
  the folds. These are development diagnostics, not independent test
  results, live predictive evidence or profitability qualification.

## Executable archive adapter

Run from the repository root with the existing ML extra and a **new,
explicitly declared development archive** of the expected Binance monthly
USD-M H1 klines and funding ZIPs plus their checksums. The adapter accepts
only a predeclared plan with a matching SHA-256 digest. The calendar study
must reserve at least 15% for a final lockbox; only monthly development
members before the lockbox start are opened. Never reuse earlier protected
holdouts for tuning. The final lockbox is not evaluated by this program.

Plan keys:

- `protocol`: `nested-model-stage1-v1`
- `symbol`: one of BTCUSDT, ETHUSDT, XRPUSDT.
- `data_start`, `lockbox_start`, `study_end`: ordered UTC ISO timestamps,
  first day of each month at midnight. Reserve sufficient history for
  all three inner folds and the initial two-class training sample.
- `embargo_seconds`: positive integer, e.g. 86400 for 24 hours.
- `families`: a list from logistic_regression, random_forest_classifier,
  neural_network.
- `outer_folds`: two to four objects containing `start`, `end`, and
  `inner_boundaries` (four ordered UTC ISO timestamps defining three
  inner validation windows).

Seal/preregister the plan and its checksum before loading the new archive.
For example, using the known predeclared digest:

```sh
python -m scripts.nested_stage1_validation --data-dir development-archive \
  --plan predeclared-plan.json --sha256 PREDECLARED_SHA256 \
  --output nested-development-receipt.json
```

The output path must not already exist. A failed run remains visibly
incomplete. Output carries source archive checksums, exact label/model code
fingerprints, environment versions, evidence counts and no promotion or
execution authority. Historical receipt times remain modeled, not broker
attestation. This change adds a bounded fixed-candidate nested protocol;
Bayesian/TPE search, pruning, plateau stress, full symmetric CPCV paths and
final lockbox evaluation remain separate work. No fresh actual-market result
is claimed by its synthetic regression tests.

## First preregistered independent challenger

The [XRPUSDT H1 plan](research/2026-12-30-nested-stage1-xrp-plan.json) was
sealed before acquiring or reading its development archive:
`f00a6304b7ef8184edf49086bcbd8801aad438cbbab104bd1535300b3e9eb8cf`.
The declared February–October 2020 development interval has August,
September and October outer tests. November–December 2020 is reserved
(61 of 335 calendar days, 18.21%). See the
[executed development result](research/2026-12-30-nested-stage1-xrp-result.md)
for 6,576 checksum-verified candles, 822 funding events and 301 outer
samples. One family passed the predictive diagnostic, with a small
improvement; no model or trading strategy was promoted. The lockbox remains
unopened. Do not rerun or tune the prior sealed protocol based on its result.


## Feature-distribution review (v0.3.18)

New nested validation receipts include the shared `feature_drift` skill:
a frozen reference histogram per feature from strictly purged training
inputs, using fixed decile boundaries (collapsed duplicate cuts), exact
low-cardinality levels and explicit below-minimum/above-maximum bins. A
later window must have the same exact declared symbol/venue/timeframe/
feature schema and strictly chronological, finite input vectors. Hash
the reference and review samples independently of their labels; attach
reference cutoff, counts and fixed bin boundaries to the receipt.

At least 100 training observations and 100 review observations are
required, with no silent resampling. Reports include both directed KL
divergences and their sum (PSI), using a fixed 1e-6 probability floor
and renormalization to avoid unbounded zero-bin ratios. PSI >= 0.25 is
a fixed **review flag**, not a calibrated statistical test. A short
review is explicitly unavailable; a non-crossing does not establish
stationarity. A feature may drift while remaining within prior support.

The report uses historical matured candidate inputs, not a prospective
or complete broker feature stream. It neither chooses model parameters
nor changes outer predictions, triggers retraining, promotes weights,
or authorizes risk/transactions. Future live drift monitoring must use
the same verified feature contract and timestamped frozen training
reference, with an independent qualification gate after any fine tuning.
Previously sealed v0.3.15 receipts remain pinned to their original
source fingerprints and are not rescored. No new market result is claimed.
