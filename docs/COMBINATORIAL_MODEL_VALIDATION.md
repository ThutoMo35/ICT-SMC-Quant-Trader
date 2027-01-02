# Fixed-model combinatorial purged development (v0.3.19)

This skill supplements chronological nested Stage 1 diagnostics; it does not
replace them or the sealed final exam. Six predeclared contiguous calendar
groups, two test groups per split, produce all 15 fits and five alternate
paths. Each group must have at least 30 valid observations. Before fitting,
validate all splits: only development rows, strictly before lockbox;
exclude training labels whose closed resolution intervals intersect the
test interval. Extend each excluded window through the later of the test
group boundary and last test-label maturity, plus the fixed post-test
embargo. Require at least 100 matured two-class training observations.

Each split trains **one fixed model**, not a hyperparameter search. It
records train/test evidence hashes, purged counts, excluded ranges, matched
training prior, weight digest and convergence. Each group occurs five
times in enumerated test splits; assign its occurrences to the next of five
paths in lexicographic split order, never by scores. Complete paths have
exactly one prediction for every eligible sample, and both log loss and
Brier vs the same split's prior. Incomplete paths have null scores and
no pooled path distribution. Report score ranges/medians and matched
prior differences, never treat the paths as independent samples.

**Limit:** CPCV can train on chronologically later observations. Purging
and embargo prevent labeled-interval overlap, not future-market
knowledge; this is not a causal walk-forward, live forecast, Sharpe
distribution or PBO estimate. PBO remains the separate CSCV diagnostic on
aligned strategy returns. No threshold, exposure or portfolio parameter
is optimized, no model is promoted, and the final lockbox is untouched.

## Preregistered ETH development challenger

Plan: [ETHUSDT H1, 2022 Jan–Sep](research/2026-12-30-cpcv-eth-plan.json),
SHA-256 `f36727eb38d38ddca4942d5c5750a76771d6d13d66527b5e3cda597c5e17416e`.
Reserve October–December (92/365 days, 25.2%); **do not acquire these
files** for development. One fixed depth-3 random forest is declared
before acquiring this new archive, to examine generalization beyond
the earlier XRP development diagnostic. Load only official monthly
USD-M H1 klines and funding archives with matching checksums from
January–September. The current release has synthetic actual-estimator
regression evidence, not a fresh ETH result yet.

```sh
python -m scripts.combinatorial_model_validation --data-dir eth-development-only \
  --plan docs/research/2026-12-30-cpcv-eth-plan.json \
  --sha256 f36727eb38d38ddca4942d5c5750a76771d6d13d66527b5e3cda597c5e17416e \
  --output new-cpcv-receipt.json
```

The output is exclusive-create. If the fixed data or sample requirements
cannot be met, record the failure; never shift cutoffs or lower
minimums. No final holdout path is accepted. Labels are historical
20bps/funding-adverse protected scanner OHLC proxies, not actual fills.
Prior sealed protocols and receipts remain unchanged.
