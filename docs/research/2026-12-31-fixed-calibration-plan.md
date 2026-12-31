# R7 — fixed base / past-only sigmoid probability calibration

Preregistered before market archive retrieval or fitting. Exact plan
JSON is the immutable asset/window/family specification. ETHUSDT
USD-M perpetual H1 January–October 2021 public exchange archive,
monthly ZIP and checksum verified, funding included in the existing
protected scanner OHLC net-positive label at 20 bps plus adverse
funding. Same eight causal features and existing nonoverlapping
scanner replay; no new indicator/P&L optimization. November–December
2021 (>=15% calendar lockbox) are reserved, never downloaded/read.
Development only; past market may have been inspected, not proven
independent, no sealed prospectives accessed.

Exactly two fixed base families, existing L2 logistic C=.1 and random
forest depth 3 (100 trees/min leaf 20, existing resource limits, seed
17). No hyperparameter search or candidate selection. Each fold trains
on observations with both issue and label-resolution strictly before
calibration-start minus 24h. Base estimator frozen; calibration inputs
are raw base predictions for distinct later rows issued at or after
calibration-start and before outer-start minus 24h, with resolution
also strictly before that cutoff. Outer scored rows are issued in
the outer interval and resolved strictly before its end. The base
scaler and parameters never see calibration or outer data; no refit
after calibration. Training min 100, two classes; calibration min
60, at least 10 in each class; outer min 30. Incomplete or
non-converged folds remain in the planned denominator; no threshold
relaxation. Raw outer evaluation allowed if valid base and outer
data but calibrator unavailable.

Fixed sigmoid: L2 logistic regression (C=1, lbfgs max 300, seed 17)
fitted on logit of base probability clipped to [1e-6,1-1e-6] and
only the separate calibration labels. Stable sigmoid at inference,
require finite positive slope, abstain on constant logits,
non-positive slope, inadequate classes/coverage or nonconvergence.
Do not invert direction or fit alternative calibrators on results.

Matched outer comparison: raw probability versus calibrated probability,
base-training prevalence and updated calibration-window prevalence
(equal label budget). Log loss, Brier, fixed reliability bins and
entropy; no trade threshold or realized strategy performance. Record
all family/fold statuses, exact data/model/calibration SHA digests,
outer matched sample identities and chronological label availability,
calibrator coefficients, fit/prediction provenance, and per-baseline
paired scores. A descriptive improvement requires every planned fold
calibrated, pooled Brier and log loss both lower than raw and updated
prior, plus at least two of three folds improving on both controls
and both scores. No statistical/production calibration verification,
trade authorization, promotion or lockbox access even if improved.

Primary methodological references:
[scikit-learn probability calibration](https://scikit-learn.org/stable/modules/calibration.html),
[Guo et al. (2017)](https://proceedings.mlr.press/v70/guo17a.html),
[Binance Public Data](https://github.com/binance/binance-public-data/).
