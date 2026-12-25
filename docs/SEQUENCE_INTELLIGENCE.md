# Internal causal sequence intelligence primitives

## Scope and current status

\`ict_smc_quant.sequence_intelligence\` is an internal research module. It is
not imported by the ordinary package facade, is not a trained transformer,
does not create ICT/SMC setups, and cannot authorize or submit orders. The
deterministic ICT/SMC scanner, its rule version, the statistical forecast
baselines, broker policy and hard risk boundaries remain unchanged.

This increment adds tested mathematical and data-contract primitives for
future sequence-model experiments. It intentionally adds no runtime
dependencies and no trained weights. A deterministic hash embedding is
provided only to test data plumbing; it has no learned semantic meaning.

## Twenty implementation patterns

| # | Pattern | Current implementation status |
|---:|---|---|
| 1 | Tokenization | Closed-bar structured tokens and timestamped lexical news tokens; provenance retained |
| 2 | Embeddings | Stable hash vectors for plumbing tests; learned market/ICT embeddings deferred |
| 3 | Positional/time encoding | Deterministic sinusoidal position plus elapsed-time encoding |
| 4 | Query/key/value | Caller-supplied linear Q/K/V projections |
| 5 | Scaled dot-product attention | Stable scaled attention primitive |
| 6 | Causal masking | Attention always excludes keys timestamped after the query |
| 7 | Multi-head attention | Independent causal heads with concatenated context |
| 8 | Feed-forward | Two affine layers with ReLU |
| 9 | Residual pathways | Dimension-checked residual addition |
| 10 | Normalization | Layer normalization with optional affine parameters |
| 11 | Softmax/calibration | Stable temperature softmax, Brier score and top-label ECE; fitted calibration deferred |
| 12 | Next-event/state prediction | Adapter converts supplied logits to a distribution; no trained predictor exists |
| 13 | Supervised loss | Categorical cross-entropy primitive |
| 14 | Sequence uncertainty | Perplexity from cross-entropy |
| 15 | Gradient optimization | Deterministic SGD update primitive; no end-to-end trainer |
| 16 | Weight decay | L2 weight-decay term in the SGD update |
| 17 | Temperature | Positive temperature parameter supported for inference distributions |
| 18 | Top-k | Candidate filter with renormalized retained probabilities |
| 19 | Top-p | Nucleus filter with renormalized retained probabilities |
| 20 | KV cache | Append-only timestamp-checked single-stream key/value cache |

The registry in source code records these statuses. “Implemented” means a
small reusable primitive exists and is unit-tested, not that a complete model
or training service exists.

## Timestamp and provenance rules

- All timestamps must be timezone-aware UTC.
- A bar must be closed. Its event timestamp and receipt timestamp must both be
  at or before the decision cutoff; otherwise it contributes no tokens.
- News tokens retain source ID, publication time and availability time.
  Text is excluded if publication or receipt occurs after the decision cutoff.
- Setup-candidate tokens are evidence descriptors only and are included only
  after the setup detection timestamp.
- A causal sequence is sorted by event time and availability time, then
  re-indexed. It never backfills future observations into an earlier state.
- Attention masks keys whose timestamp is later than the query timestamp.
- The KV cache is append-only, requires contiguous positions and non-decreasing
  timestamps, and filters reads by query time.

These rules address event-time and receipt-time leakage at the primitive
boundary. Feed adapters must still provide trustworthy timestamps, clock
synchronization, source provenance and corrected/revised-event history.

## Validation and training protocol

\`purged_walk_forward_split\` constructs one chronological train/validation/test
fold. It removes training observations whose label-end time reaches the
validation boundary minus the embargo, and removes validation observations
whose label-end time reaches the test boundary minus the embargo. Call it with
successively later cutoffs to construct walk-forward folds. It never shuffles.

For a future trainer:

1. Freeze the dataset version, source manifest, event/receipt cutoff policy,
   feature definitions, label horizon, code revision and random seeds.
2. Fit scaling, imputation, feature selection and model weights on train only.
3. Use validation only for model selection, early stopping and probability
   calibration. If labels overlap, derive purge/embargo lengths from actual
   label and feature availability intervals.
4. Keep the final test period untouched until the complete pipeline and
   thresholds are frozen; evaluate it once per release candidate.
5. Report forecast losses, Brier score, ECE, calibration curves, uncertainty,
   turnover/cost-aware replay metrics and fold-by-fold results separately.
6. Run feature ablations, parameter sensitivity, regime segmentation,
   bootstrap uncertainty and drift checks against the protected deterministic
   baseline. Do not infer trading edge from sequence loss or perplexity alone.
7. Store model/config/dataset hashes, seeds, fold boundaries, label horizons,
   calibration parameters, feature versions and test outputs for reproduction.

The current code provides split construction and basic calibration metrics,
but it does not yet contain a trainer, fitted calibrator, ablation runner,
drift detector, historical-data adapter or market-performance report. Those
remain explicit follow-on milestones.

## Integration and execution boundary

The sequence module is deliberately not imported into \`__init__.py\`. Its
outputs are not wired to \`scan_bars\`, trade planning, broker adapters or
execution. A future research consumer may annotate an existing setup with
sequence evidence, but it must not change the protected setup gates or the
risk governor's decision. The hard risk governor remains the sole execution
authorization authority and must fail closed.

No broker connection, account setting, demo/live order path or deployment was
changed. No historical market data was used in these unit tests. Fixtures are
synthetic software tests only and are not market-performance evidence.
