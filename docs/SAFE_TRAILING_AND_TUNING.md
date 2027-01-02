# Safe trailing protection and separate tuning stages

The existing quote-driven paper engine now uses a shared one-way ratchet
with the existing research protection functions. When trailing is enabled,
it arms at one initial price-risk distance (1R) from the **actual simulated
fill** by default; distance remains the chosen ATR-derived or supplied
distance. Stop improvements must reach at least 10% of the trailing
distance by default. Both may be explicitly varied in shadow experiments.
A stop never widens or crosses the executable mark, and the target is
unchanged. Any existing SL/TP is evaluated ahead of a new adjustment.
Too-wide spreads suppress new ratchets and break-even updates, not existing
protective exits; a gap through a stop settles at the observed executable
side, not the ideal stop. Cost-aware break-even is retained, without a
guarantee of cost recovery on gaps. Historical OHLC labels share the
activation method, update only after closed bars, and can separately cap
trailing spread when measured. To reproduce the legacy eager historical
trailer specify trailing_activation_r=0 and trailing_step_r=0. Do not
compare changed label definitions as identical experiments.

The broker trailing preview is separately nonmutating. It requires a
verified quote and inventory, original protected stop, current stop, and
exact tick size/point/stops/freeze contract values. It rounds away from
market, retains target, refuses crossed/frozen/unverified/off-grid stops,
wide spreads, and calculates a hypothetical candidate only if tighter
by at least the configured step. No order-send or amendment authority.
Actual MT5 trailing is terminal-side, while existing broker SL/TP are
server-side; terminal disconnect can stop trail updates, and a price gap
can exceed the intended stop loss. See [MetaTrader trading principles](https://www.metatrader5.com/en/terminal/help/trading/general_concept)
and [MQL5 spread and stop/freeze levels](https://www.mql5.com/en/book/automation/symbols/symbols_spreads_levels).
Existing native service remains check-only and does not manage any existing
position. This code is paper/preview validation, not a live trading route.

## Separate optimization results

**Execution parameter sensitivity:** fixed 3×ATR initial protection and
0.5% unlevered comparison risk budget, 11 historical daily series, EMA
and momentum controls. Pre-2016 development 9 grid combinations per
control, activation 1/1.5/2R × distance 2/3/4 ATR, minimum ratchet .1 distance,
one-way close-based adjustment effective next bar, adverse gap stop.
Require all axial neighboring grid cells positive median return, ≥6 positive
assets, median PF ≥1.15, Sharpe ≥0.5 and DD ≤8%. No robust plateau passed.
Diagnostic maximin-neighbor selections only (not promotions): EMA 2R/3ATR;
momentum 1R/4ATR. In previously seen 2016+ retrospective at extra 20bp
round-trip costs and adverse 1bp/day carry:

| Control | Median return before → trail | Median PF before → trail | Median DD before → trail | Closed episodes before → trail |
|---|---:|---:|---:|---:|
| EMA | -12.08% → -12.35% | .256 → .418 | 14.84% → 14.35% | 484 → 828 |
| Momentum | -11.38% → -11.98% | .318 → .505 | 13.09% → 13.12% | 1194 → 1604 |

These are descriptive cross-asset medians, not portfolio results. Neither
configuration improved stressed net return; more frequent reentry/turnover
offset the PF improvements. Regenerated exact no-trail baseline metrics
and independent safety checks. The reference replay uses latched
activation and updated completed-bar ATR; paper engine uses the
specified distance and current executable quote; these are related
diagnostics, not exact execution equivalence. No parameter promotion.

**Base model hyperparameter sensitivity:** seven major FX daily archive
series, causal prior close features, predict next observed weekday open to
following open direction, labels mature only at latter open. Expanding
2007–09/2010–12/2013–15 development folds with seven-calendar-day maturity
embargo and validation endpoint purge, independent fixed candidate trials
logistic C=.01/.1/1, RF depth2/4. Fit scaler/models only on training
observations. Select minimum pooled OOF log loss before retrospective
evaluation. OOF n=16,279, best candidate logistic C=.01 (log loss .692519,
Brier .249685), slightly worse than one-feature momentum (.692418,
.249635). Per-pair prior .694005/.250428. In previously seen retrospective
2016–Dec27 2026 n=20,028, frozen model log loss .693790 and Brier .250317
vs prior .693598/.250225 and momentum .693719/.250281. Date-cluster
20-day bootstrap differences include zero versus both baselines.
Predictive evidence gate fails; no model promotion. Historical archive
provenance and quotes unverified. Rolling features can include gaps in
older daily series; this is not an untouched holdout or actual forward
test. No sizing, trade thresholds or PnL objectives fitted with the model.

Reproduce both read-only analyses locally:
```
python -m scripts.trailing_plateau_reference path/to/forex-intelligence-bot.zip new-trailing.json
python -m scripts.fx_predictive_tuning_reference --archive path/to/forex-intelligence-bot.zip --output new-model-tuning.json
```
Install the existing ML optional dependencies for the latter. Source data
and exact prices remain local. Reports are aggregate research diagnostics,
not instructions to trade. Use the existing prospective benchmark and
protected runtime validation for future evidence; no retuning the
already issued forward observations.
