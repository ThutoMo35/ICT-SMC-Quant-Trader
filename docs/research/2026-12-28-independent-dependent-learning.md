# Independent and dependent model learning — ETHUSDT

## What changed

The existing canonical model registry now recognizes the classical model
types used here, and distinguishes computational/training dependencies
(ensemble membership, feature feeds, teacher and distillation) from
informational comparison/challenger links. A topological dependency plan
groups independent nodes into layers and rejects cycles before mutation.
Independent means independently fitted/parallelizable, not statistically
independent evidence. No execution/order/sizing permission.

The existing ML catalogue gained two different tree learners (ExtraTrees
and gradient boosting classifiers) plus explicit random forest classifier
factory. Four frozen independent classifiers feed a separate dependent
regularized logistic stack. No base hyperparameters were tuned with the
stack; only chronological out-of-fold probabilities are used to fit it.
The final base model refits preserve fixed configuration and causal labels.
All model cards carry exact dataset and in-memory fitted estimator hashes
(non-loadable evidence; no deployed artifacts). Missing or tampered
dependencies are rejected. No runtime trade authorization.

## Historical experiment

Protocol fixed before downloading the January–June 2024 ETHUSDT
USD-M H1 development archive. 12 development ZIPs plus checksums; October–
December evaluation obtained only after development receipt sealed (SHA-256
86dffa3807832a92f6f493475cc7f2659005d124ed36365ec0aeb8745a0e8c57).
Exact development reproduction, code/environment and estimator
fingerprints all matched before opening evaluation. Historical data may
have been observed by earlier work; this is not globally unseen or live
forward evidence. Existing protected scanner, 1.5 ATR stop, 2R target,
stop-first ambiguity, risk <=0.5%/1x notional, 6/12/20bps and adverse
actual funding. Fixed .55 score gate; no training on evaluation.

Three OOF folds: train 166/268/370, validation 104/102/191, total
397 nonduplicate OOF predictions. All four OOF base scores and equal
blend were worse than the training-prior Brier .23744. The dependent
stack is fit solely on these resolved, purged OOF predictions; no
in-sample meta score is presented as evidence. OOF prediction correlations
range 0.21–0.74, so four models are not four independent votes.

| Later evaluation, 263 matched opportunities | Brier | Log loss | Selected | 20bp net return proxy |
|---|---:|---:|---:|---:|
| Prior-only | .239181 | .671359 | 0 | abstain |
| Logistic | .244422 | .682562 | 6 | +0.21% |
| Random forest | .244589 | .682904 | 0 | abstain |
| ExtraTrees | .239349 | .671731 | 0 | abstain |
| Gradient boosting | .252461 | .700524 | 17 | -2.20% |
| Equal blend | .243572 | .680697 | 0 | abstain |
| OOF stack | .239178 | .671373 | 0 | abstain |

The dependent stack beats equal aggregation and the individual models on
these predictive measures, but only marginally beats prior Brier and is
slightly worse than prior log loss. It selects no trade. The 6-trade
logistic profit is insufficient. Underlying protected baseline -18.03%,
profit factor .725, win rate 39.54%, max closed drawdown 19.15%, Sharpe
-4.119, Sortino -5.141, Calmar -2.848, raw Kelly -0.150. All net risk
screens fail. More architectures or more dependencies do not by themselves
yield positive edge. The correct behavior is abstention; neither weight
selection nor performance warrants promotion. Real forward demo remains
unproven. 
