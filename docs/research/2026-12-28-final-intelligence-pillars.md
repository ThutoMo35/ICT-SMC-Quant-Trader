# Remaining intelligence pillars and reference-code audit (2026-12-28)

## Knowledge consolidation
Four submitted catalogue files contain two byte-identical pairs (960 source
rows, 480 named entries before deduplication). The six new pillars are
microstructure/order book, options/volatility surfaces, cross-asset macro,
behavioral/NLP, on-chain/DeFi and institutional risk/treasury. The fifth
attachment is a proposed implementation and roadmap, not another numbered
catalogue. The original 1,545 rows and 1,421 unique names grow to 2,505
source rows and 1,900 unique normalized names (605 duplicate rows, five
definition-review flags, 81 component keys). This is one searchable index,
not 1,900 implemented strategies. Status counts: 1,030 unsupported market/data,
714 reference-only, 131 shared component, 15 excluded from execution,
6 historical proxies and 4 implemented diagnostics. No concept authorizes execution.

The preceding Windows installer and APEX checks failed because Git's CRLF
checkout transformed the UTF-8 bytes of the hash-bound JSON resources. A scoped
.gitattributes entry preserves exact bytes; integrity checking remains strict.
The two-copy variant importer now compares each repeated group against its
own prior definition rather than the first definition in another group.

## Prototype audit and bounded implementation
Do not copy the supplied sample verbatim:
- Its symmetric K-fold can train on future events, and the purported embargo
  is based on row count rather than resolved label intervals. Its Gaussian
  mixture is an independent emission classifier, not an HMM.
- Close-only long labels omit opposing direction, intrabar stop/target order,
  spread, adverse gap and funding. Arbitrary assumed payoff and predicted
  probabilities do not justify Kelly sizing or high notional exposure.
- Truncated partial-window fractional differences vary in definition during
  warmup; neither this transform nor a Gaussian mixture proves stationarity
  or trading edge. Synthetic regime paths do not prove net profitability.

Reuse the existing data pipeline, triple-barrier and protected replay,
chronological split, validation ratios, risk analytics, governance and
reconciliation. The split now excludes labels finishing in the pre-test
embargo, not just starts. Strict complete-window fractional differentiation
is optional, preserving legacy behavior for existing callers. The supplied
prototype's random forest is evaluated only as a fixed, past-only advisory
challenger; no baseline or risk-authority replacement.

## Real historical experiment
Reproduce with `PYTHONPATH=. python scripts/protected_meta_validation.py TRAIN_DIR TEST_DIR OUTPUT.json`.
Use checksum-verified Binance USD-M BTCUSDT monthly 1h klines and funding
archives, Jan-Jun 2021 training, Jul-Dec 2021 locked historical evaluation.
The protocol hash was recorded before archive retrieval; the model fit precedes
opening the holdout. The historical period may have been seen in other project
experiments and is not prospective. 8,760 bars, 1,095 funding events, 24
independently checksum-verified ZIPs. 555 resolved training examples; 555
matched held-out protected opportunities after feature warmup. Fixed random
forest with 200 trees, depth 4, leaf size 15, threshold .65; net cost outcome
labels, 24h pre-test gap, 0.5% nominal stop-risk cap, <=1x notional, 20bps
round-trip cost stress plus adverse funding. No HMM is claimed. No threshold
optimization on the held-out sample.

| Metric | Protected baseline | ML filter |
|---|---:|---:|
| Trades | 555 | 0 |
| Win rate | 40.72% | unavailable |
| Compounded closed proxy | -32.44% | 0% (no trading) |
| Profit factor | 0.729 | unavailable |
| Sharpe | -4.756 | unavailable |
| Sortino | -5.457 | unavailable |
| Calmar | -1.667 | unavailable |
| Closed max drawdown | 32.44% | 0% (no trading) |
| Raw Kelly | -15.16% | unavailable |

Baseline also negative at 6bps (-11.45%) and 12bps (-21.14%); funding
stress included. Brier 0.242062 vs training-prior benchmark 0.242026.
Neither probability accuracy nor profitable trading improved; the ML filter
abstained on all 555 opportunities and failed the historical gate. This is not
a profitable result or a deployment certificate. The protected baseline and
independent hard governor remain intact. Exact metrics and archive digests:
[JSON result](2026-12-28-protected-meta-validation.json).

## Remaining
Do not lower the threshold using the evaluation sample. Next evaluate
pre-registered matched premium/discount and OTE efficacy and past-only regime
selection on separate data with explicit transaction costs. Options, level-3,
dealer positions, verified FX ticks and actual broker fills require suitable
data/permissions. Actual demo account commissioning, prospective evidence and
the quarantined media security gate remain open.
