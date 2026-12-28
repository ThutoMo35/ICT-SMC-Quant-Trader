# Forex meta-intelligence and decision-layer audit

Three supplied files: two copies of the same ForexMetaOrchestrator prototype,
and a README for an FXI decision layer. The README describes source files
and historical results but did not include its actual modules or raw report;
the reported 23 out-of-sample trades with flat cost are not independent proof.
Existing protected ICT/SMC scanner, EQ/PD/OTE arrays, session/DST, macro
quarantine, triple-barrier labels, causal fixed-width fractional differencing,
walk-forward validation, independent risk caps and mirror-descent optimizer
are retained instead of importing duplicate pipelines.

Critical defects in supplied code:
- `true_ret.shift(-1)` generates model predictions with future returns.
  Synthetic performance is invalid even before evaluating strategy efficacy.
- Gaussian mixture labels and unverified historical states do not establish HMM
  regime forecasting. A regime or news feature is not authority to execute.
- Correlation distance with Ward linkage after replacing missing correlation
  by zero has no verified Euclidean geometry; forced cluster count doesn't
  establish independent alpha. Selecting on the same outcomes used to assess
  success is selection bias.
- Invented confidence-to-win-probability formula makes bearish signals produce
  zero Kelly size and is not a calibrated probability; no such sizing adopted.
- Friction omitted commission, adverse gap/slippage, broker-specific financing
  schedules, and account-denominated conversion. Wednesday triple swap is
  not universal; sessions and holidays depend on venue and DST.
- Raw pair strings and signed weights do not establish actual currency amounts.
  Rescaling existing holdings is not a safe hard risk decision.

## Implemented and integrated
Extend the existing mirror_descent optimizer with versioned, scope-bound
resolved forecast rounds. History is bounded at 512 nonoverlapping episodes,
128 streams; reject future outcomes, overlap, changed versions, missing or
duplicate members. Absolute Spearman rank-correlation connected components
merge highly dependent and inverse-duplicate outputs (threshold .90).
Select representatives by training Spearman IC and absolute error in first half;
score second half prequentially against the full equal-weight pool; apply
existing bounded Hedge update only after each resolved observation. No fixed
target number of groups, no independent alpha claim. Report weighted gross
bps, disagreement and an out-of-training prediction-range check (not feature
drift or PSI/KL); veto if evaluation error fails comparison or range breached.

Optional unified paper runtime review requires both qualified model evidence
and explicit 2.5x gross lower-bound all-in friction hurdle, including current
spread, round-trip commission, adverse swap and slippage/gap reserve. Missing,
stale, mismatched or invalid cost observations cannot pass. BUY and SELL use
side-relative gross bps. The review cannot replace the original conservative
all-member evidence floor or grant a risk reservation. The existing eight
member limit for runtime forecasts is unchanged; larger 128-stream review is
offline advisory diagnostics. Bad legacy optimizer history now abstains rather
than crashing. No synthetic confidence-to-Kelly conversion or live order path.

Currency-factor helper requires explicit contract base/quote metadata, signed
base units, marks, causal conversion rates, actual reporting currency, equity,
and a caller-specified net cap. It reports each marked net/gross currency
exposure and breaches without changing quantities. No guessed symbol slicing,
automatic resizing or broker authorization. Actual broker-account factor
coverage requires verified all-contract FX metadata and conversion receipts.
Existing gross exposure, stop and margin governor stays independent.

## Verification
Primary historical source: Federal Reserve FRED DEXUSEU indicative USD per EUR
(1999-01-04 through 2024-12-31, 6,520 nonmissing observations).
Protocol source hash fixed before download; 120 deliberately redundant causal
lag-rule variants, **not 120 trained neural nets**, use only observations with
assumed 14-calendar-day publication delay. 450 resolved non-overlapping
indicative return forecast rounds, 225 selection then 225 prequential comparison.
No vintage/release timestamp verification and no executable quote/cost path.
120 streams condensed to 5 correlation groups and 5 selected representatives.
MAE 71.30 bps vs 68.30 bps equal-weight baseline (symmetrically signed
variants cancel to a zero-return forecast), approximately 4.4% worse. All
training ICs were weak (.014–.074); ensemble unqualified, no promotion.
[Reproducible JSON](2026-12-28-forex-pool-diagnostic.json).
Fixture tests cover 120 streams, both helpful and harmful de-crowding,
version/time/scope mismatch, stale/unknown costs, opposing directions, correlated
USD legs, missing conversion, and no reservation on required-review failure.
Missing source datasets, broker statements, actual verified swaps/fees, HMM
and real trained model histories remain separate evidence requirements.

Next: actual premium/discount and OTE protected replay, verified FX account
inventory, macro/calendar and prospective demo validation. No autonomous broker
orders, policy relaxation or deployment-readiness claim.
