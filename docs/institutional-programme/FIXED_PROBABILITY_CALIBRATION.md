# R7 — separate past-only probability calibration

**No predictive calibration diagnostic qualified.** The nested Stage 1
library previously attached descriptive reliability reports only.
`nested_stage1.fixed_calibration_development` now reuses its canonical
purged chronological partition, resource-bounded sklearn base fitting,
prediction, model-weight hashing, loss and fixed-bin reliability methods.
It adds a distinct fixed-model calibration protocol, not a new trading
strategy, not a jointly selected hyperparameter or sequence-model
calibrator. No automatic model selection/promotion or execution changes.

The base fit ends strictly before calibration-start minus embargo. The
calibrator sees only later matured historical proxy outcomes resolved
strictly before outer-start minus embargo. The base weights are hashed
before and after both prediction operations; mutation or resource
deferral produces explicit abstention with all planned folds retained.
The separate monotone L2 logit-sigmoid has fixed C=1, positive fitted
slope required, fixed clipping for raw logits, and coverage/class
minimums; a reversed relationship does not become a tradable reversal.
Outer probabilities from the same frozen base are compared raw,
calibrated and two prevalence baselines, including an updated prevalence
using exactly the same calibration label budget. Log loss, Brier and
descriptive reliability/entropy reports do not themselves establish
independent calibration or profitable trading.

## Actual frozen development study

[Plan](../research/2026-12-31-fixed-calibration-plan.md) and exact
machine-readable plan frozen at 11:04:44 UTC; retrieved checksum-verified
Binance ETHUSDT USD-M H1 archive January through October 2021 at
11:05:14 UTC, 20 ZIPs/checksums pairs (40 files), 7,296 continuous H1
bars and 912 funding observations. November–December 2021 not
downloaded/read, and no protected prospective records entered this test.
The price history may be previously viewed; this is a new fixed
diagnostic, not a claim of independent untouched market history.
Existing protected scanner net-positive OHLC label proxy after 20 bps
and adverse funding, not actual broker/exchange fills. Three outer
folds, 488 unique historical opportunities per model (976 scored
model-event records), not 976 independent trades. Train / calibration /
outer sizes respectively 244/197/197, 446/194/194, 644/191/97.

| Fixed model | Raw log loss | Calibrated log loss | Base prior log loss | Updated prior log loss | Raw Brier | Calibrated Brier | Updated prior Brier | Folds beating both controls |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L2 logistic C=.1 | .685133 | .686173 | .686797 | .687842 | .246129 | .246553 | .247349 | 0/3 |
| Random forest depth 3 | .688449 | .687416 | .686797 | .687842 | .247689 | .247154 | .247349 | 1/3 |

All six base/calibration combinations fit and were scored. Sigmoid
improved the pooled RF versus its raw prediction and calibration-window
prior, but RF calibrated log loss remains worse than the original
training prior and only one fold meets the fixed joint improvement
criterion. Logistic calibration reduced its fixed-bin ECE in all three folds, yet worsened pooled proper scores: calibration error alone does not establish better predictive skill. Both families fail
the predeclared diagnostic gate, not an acceptable reason to widen
risk, select new thresholds on this known sample, or assume high
confidence is synonymous with high accuracy. Reliability summaries
by fixed bins and fold are in the [exact summary JSON](../research/2026-12-31-fixed-calibration-development.json).

Final exact run with the added base-weight immutability guard
reproduced every prediction and fold score byte-identically, without
any parameter reselection. Plan SHA
`097463f41ddeb6f20ded5ba05a1f6bf68134912472fdb03f648782cabf45bfa3`,
development observation SHA
`51c13afde3a7c547370f077b750103ececac0049d8b5ba94442a9881207e5469`,
OOF prediction SHA
`8d85f7008996f43c1fff926e832d663fb552c6c715d2318c75117c832e05c986`,
final source fingerprint
`b4bfb187b95b91b4575e24810caf94c9bbd731e9e303c1e8b01acc6e8b0a4970`,
final full report SHA
`8baa48fd62fe53875b5571d9bbb992a4651ae0b946b4549dd94f28e9281ade54`.
Current actual trading profitability, Sharpe/Sortino/Calmar/Kelly and
live calibration remain unestablished by probability scores. No
trade or broker authority; do not optimize this negative calibration
study. Continue separate independent evidence-gathering.

Sources: [scikit-learn calibration](https://scikit-learn.org/stable/modules/calibration.html),
[Guo et al. (2017)](https://proceedings.mlr.press/v70/guo17a.html),
[Binance Public Data](https://github.com/binance/binance-public-data/).
