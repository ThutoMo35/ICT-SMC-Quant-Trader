# Expanded strategy/intelligence catalogue and selection-bias audit

## Source reconciliation (actual supplied rows, not advertised totals)

| Attachment | Listed records |
|---|---:|
| Pasted text(20261228-191013).txt | 100 |
| Pasted text(20261228-191014).txt | 100 |
| Pasted text(20261228-191016).txt | 100 |
| Pasted text(20261228-191017).txt | 100 |
| Pasted text(20261228-191019).txt | 150 |
| Pasted text(20261228-191020).txt | 175 |
| Pasted text(20261228-191021).txt | 200 |
| New source records | 925 |

Earlier four files: 620 source rows, 500 distinct names (one identical
120-row file). New four strategy extensions and three intelligence
blueprints: 400 strategy/model concepts + 525 intelligence concepts.
The advertised numbering skips groups 22–26 (#526–625); they were not
provided and are not invented. Four exact normalized name overlaps:
Dynamic Volatility Targeting, Minimum Correlation Algorithm (MCA),
Combinatorial Purged Cross-Validation (CPCV), Probability of Backtest
Overfitting (PBO). Preserve the different supplied definitions and both
source references under one identity, explicitly flagged for review.
No silent overwriting or duplication.

**Consolidated 1,545 input records, 1,421 distinct named concepts, 124
duplicate rows, 79 component keys** (including reference/infrastructure
families; not 79 executable engines). Existing 18-family strategy
registry unchanged. Canonical catalogue v2 manifest plus four disjoint
checksum-bound resource shards, packaged in wheel. Registry/index/lookup/
searchable UI access one logical catalogue; validate counts, source refs,
SHA256, and unique IDs. Source text remains unverified hypotheses, never
executed as instructions. Role distinctions include intelligence
component, theorem/model, strategy hypothesis, execution or portfolio
method. Four conflicting same-name definitions are review-marked.

| Maturity | Count |
|---|---:|
| Historical proxy | 6 |
| Implemented validation diagnostic | 4 |
| Shared existing component / prerequisite | 124 |
| Reference only | 712 |
| Unsupported product or data | 563 |
| Excluded from execution (abusive/predatory methods or regulated wagers) | 12 |
| Total | 1,421 |

Knowledge linkage includes point-in-time data, existing purged evaluation,
labels, regime and session intelligence, calibration, risk limits,
durable reconciliations, secrets, provenance and controlled learning.
Each label remains a reference or partial component until a concrete
implementation and integration test prove it. Full PBO/CSCV below is not
the same as purged combinatorial model training (CPCV). Mathematical
martingale theories do not authorize martingale position sizing. No
unsupported venues or order routes activated. Do not claim 1,421
executable, trained or profitable strategies.

## Corrected and implemented selection safeguards

The existing `validation.deflated_sharpe_ratio` used an unscaled standard
normal maximum as a Sharpe hurdle. This conflated the scale of trial
Sharpe estimates with annualized or standard-normal units. Replaced with
the published expected-maximum approximation using nonannualized
per-period Sharpe dispersion, Euler constant and two Gaussian quantiles.
The compatibility API defaults to explicitly documented zero-skill IID
dispersion approximation if trial dispersion is not supplied. Actual
selection report uses observed cross-trial dispersion; raw trial count is
a diagnostic stress, not proven effective independent count.

Added Probabilistic Sharpe Ratio against specified hurdle, Deflated Sharpe
probability, minimum-track-record approximation (unavailable when
observed Sharpe <= hurdle), and CSCV probability-of-overfitting diagnostic.
Use aligned simple periodic account-proxy returns, including zero-trade
days. CSCV uses equal contiguous blocks, selects best training Sharpe,
ranks on complement, averages tied selections; constant/undefined
partitions fail closed, exact duplicate trial paths rejected. Explicitly
report strictly below-median and median-or-worse fractions, negative OOS
Sharpe fraction. This is a fixed-return-path selection diagnostic, **not**
purged model retraining or forward validation. Screen requires positive
winner, DSR >= 0.95, both rank-degradation rates <= 0.25; these are internal
diagnostic thresholds, not sufficient for deployment or allocation.
Serial dependence, changing markets, imperfect simulation and trial
correlations limit interpretation. Existing hard governor remains sole
independent execution boundary.

The session matrix now computes the same diagnostic on its predeclared
unrestricted *training* paths at 12 bps, no test results consulted, and
optimization needs flags missing/unqualified selection evidence.
Calendar-day closed-trade proxy not actual NAV or funding accounting.
An invalid or insufficient training matrix cannot fabricate a DSR/PBO pass.
Existing optimization panel also exposes a separately dated historical audit.

Primary references:
- Bailey and López de Prado (2014), [The Deflated Sharpe Ratio](https://www.davidhbailey.com/dhbpapers/deflated-sharpe.pdf).
- Bailey, Borwein, López de Prado and Zhu (2015), [The Probability of Backtest Overfitting](https://www.davidhbailey.com/dhbpapers/backtest-prob.pdf).

## Actual prior-viewed historical selection audit

Re-acquired exact BTCUSDT USD-M 2022 July–December M15 and funding source
archives, twelve official-checksum-verified ZIPs. 17,664 bars, 552 funding
events; existing protected 15 standalone + 3 combined unrestricted day
paths; 20 bps plus adverse historical funding, fixed nominal stop-risk
ceiling as in the prior weekday protocol. Aligned 184 daily closed-return
proxy observations. No new holdout acquisition or candidate tuning.

| Statistic | Observed diagnostic |
|---|---|
| Raw trials | 18 |
| Top-ranked trial (not profitable) | New York ORB |
| Winner per-day Sharpe | -0.15405 |
| Observed trial Sharpe dispersion | 0.46121 |
| Expected maximum null hurdle | 0.85502 |
| PSR against zero | 2.02% |
| DSR under raw-count/dispersion stress | Approximately 0% |
| CSCV 8 equal blocks | 70 valid partitions, 0 invalid |
| Below median OOS rank | 0/70 |
| Selected **negative** OOS Sharpe | 70/70 |
| Diagnostic screen | UNQUALIFIED |

Low relative-rank degradation is not necessarily profitable: the selected
rule retained relative rank while remaining economically negative in
every complementary split. The rank statistic alone would miss the
failure. No minimum track-record estimate when hurdle unmet. Negative
net results remain negative; do not lower thresholds or optimize on this
observed sample. Complete dated audit with source checksums is the single
packaged receipt `src/ict_smc_quant/resources/selection_bias_audit.json`.
Reproduce `python scripts/selection_bias_audit.py ARCHIVES OUTPUT.json`.

## Tests and remaining work

579 full Python tests, compilation and dependency consistency passed.
Tests cover source-count and shard integrity, overlapping definitions,
published benchmark scaling and monotonicity, duplicate/constant/misaligned
path rejection, 70 CSCV partitions and actual risk gates. Fresh wheel
contains manifest, four shards and dated audit. Frontend build passed;
actual loopback Chromium passed all 19 cockpits, including audit and searchable catalogue.
Prior head 2cf9772ec428d84076e6807b292f306e493cfc37 all required CI green,
optional-media audit remains quarantined. Exact new-head CI pending.

Next: validate premium/discount array net efficacy against matched
baseline in a new historical development period and lock real
out-of-sample evaluation before viewing it; past-only regime choice
must pass cost and uncertainty gates. Actual Windows MT5 account not
connected. No real/demo orders, no promoted candidates, no deployment.
Milestone seven efficacy remains open; 6/9 major work packages cleared.
