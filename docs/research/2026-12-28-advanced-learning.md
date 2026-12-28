# Learning families and mathematical diagnostics

The existing model catalogue already includes supervised classifiers, KMeans,
PCA, Isolation Forest, GRU, LSTM, CNN, DQN and hybrid quantum/classical
architecture contracts. Reused the existing registry and software resource
guard rather than duplicating them. "SVN" is interpreted as SVM in this
ML context. Long GRU is a longer bounded causal window, not a separate
architecture. QNN resolves to the existing quantum_hybrid contract.

## Actual historical learning diagnostic

BTCUSDT USD-M H1 archives from the earlier hybrid replay (already examined;
not a new independent holdout). 593 prior matured cost-net-positive labels,
579 later matched observations. Same 24h embargo; each scaler, PCA and
cluster transform fitted on training only, no calibration on evaluation.
Fixed CPU classifiers and no parameter optimization after evaluating.

| Model | Balanced accuracy | Brier | Log loss |
|---|---:|---:|---:|
| Prior-only | .500 | .23403 | .66093 |
| SVM | .498 | n/a (uncalibrated margin) | n/a |
| KNN | .500 | .27883 | 1.51429 |
| ReLU MLP | .511 | .24201 | .67781 |
| Logistic | .519 | .23908 | .67162 |
| Logistic + train-fit PCA/regime membership | .504 | .23928 | .67211 |

No probabilistic model beats the prior-only Brier/log-loss reference. The
ReLU MLP reached its 50-iteration cap; no extra tuning on this period.
KMeans trained three clusters; evaluation counts 111/243/225; PCA retained
six components (95.92% training variance); Isolation Forest flagged 77/593
training and 130/579 evaluation observations as anomalies. Cluster and
anomaly labels are not buy/sell signals or evidence of a causal regime.

ANOVA of matched net returns grouped by train-fitted cluster: F=1.61154,
eta²=.00556. MANOVA of net return and holding duration: Pillai=.00603.
Both descriptive only; temporal dependence and model selection prevent
naive p-values. The implementation supports conditional block permutations
only for explicitly justified exchangeability. Evidence set intersections,
risk inequality margins, and causal backward-scaled feature trajectories
are separately tested. Trajectory is a local observed derivative, not a
recovered predictive global vector field. No risk-governor modifications.

## Actual CPU sequence training

Optional isolated PyTorch CPU runtime (2.9.1+cpu for this temporary test;
not installed in the normal production environment, not a security approval).
Same archive windows already used; 391 examples train before 1 May 2025
with 24h gap, 212 later May–June LoRA adaptation, 593 historical 2026
evaluation examples. Fixed 128 H1 causal close-based log-feature window,
hidden size 8, two training epochs, target net protected log equity proxy
in bps. No risk/order routing.

| Model | Later MAE (bps) | Frozen training-mean MAE |
|---|---:|---:|
| GRU-128 | 46.8684 | 44.6648 |
| LSTM-128 | 46.8387 | 44.6648 |
| 1D CNN + ReLU | 46.7555 | 44.6648 |
| GRU + frozen-base LoRA | 46.8680 | 44.6648 |

LoRA trained only low-rank A/B projection, unchanged base/scaler.
No architecture beats the simple mean; no promotion or claim of profitability.
The backend checks resource limits, chronology, and weight digest. Trained
in-memory cards are not deployment artifacts. DQN and QNN are outside this sequence backend; the separate bounded
numerical prototypes below are not validated financial models.
`docs/CPU_SEQUENCE_BACKEND.md` documents optional runtime setup boundary.

## Contextual exit learner (user-supplied online learner)

The supplied Python prototype has a useful full-information idea, but
filters on future filled status, credits equity at decision rather than
at exit, fills missing context with defaults, lacks cost and receipt
validation, and performs randomized exploration. Reused the existing
mirror descent and realized-R arithmetic for deterministic shadow research:
12 explicitly evidenced context categories, skip plus five user-specified
exit styles, same-entry complete paired quote-replay rewards, mature
receipt-only updates, min prior context samples and conservative positive
score, skip on ties, no exploratory orders. Enforces complete costs, full
exit fractions, time ordering, immutable receipt digests and exact scope.
Hashes prove integrity, not authentication; common-entry counterfactuals
do not resolve fill selection bias. Raw cumulative net-R is not account
equity. The old actual quote study lacks all five arm outcomes and verified
context/cost receipts: fixture tests validate logic only; no invented
real-data bandit training or actual fills.

## QNN and DQN numerical research prototypes

Both canonical architecture keys now have bounded numerical primitives
separate from the sequence backend. QNN runs exact classical two-qubit
statevector simulation (RY encoding, CNOT, trainable RZ/RY, Pauli-Z readouts,
parameter-shift gradients); known basis/Bell states and finite-difference
gradient checked. DQN runs a fixed-target Bellman TD/Huber update on
explicit bounded simulator transition batches, ReLU MLP, terminal-mask and
clipped gradient; caller-attested simulator identity does not prove
provenance. Neither has an environment/action dispatch path or is trained
on credible financial simulator transitions. Both passed synthetic
numerical fixture tests only. No quantum hardware, advantage, validated
policy, broker permission, or financial performance is claimed.
