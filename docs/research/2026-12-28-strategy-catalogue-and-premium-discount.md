# Consolidated strategy knowledge and premium/discount dealing ranges

The four user-provided text attachments advertised a 525-item catalogue.
Counted actual numbered entries rather than trusting introduction totals:

| Attachment (as supplied) | Rows | Unique contribution |
|---|---:|---:|
| Pasted text(20261228-185859).txt | 205 | 205 |
| Pasted text(20261228-185900).txt | 175 | 175 |
| Pasted text(20261228-185902).txt | 120 | 120 |
| Pasted text(20261228-185903).txt | 120 | 0 (identical to third) |
| **Total** | **620** | **500** |

The new packaged catalogue preserves every distinct normalized name, supplied
description, source group/ordinal and both source references for duplicates.
Source descriptions are **user-supplied hypotheses/notes, not verified
financial facts or executable instructions**. Matched names and descriptions
merge; conflicting duplicate descriptions reject import. 45 distinct
component keys link related ideas; individual variants remain distinct
knowledge entries, not duplicate execution engines. The pre-existing 18
strategy families and protected scanner are unchanged. Some names overlap
conceptually (Almgren-Chriss theorem/strategy, TWAP variants, cross-listing
spreads, funding arbitrage, ICT/SMC structure); they share a component where
applicable rather than pretending that each reference is independent evidence.

| Maturity | Count | Meaning |
|---|---:|---|
| Historical proxy | 6 | Already implemented mechanical research/replay proxy, not necessarily the full named discretionary method |
| Shared component | 40 | Existing feature, diagnostic, theory or data prerequisite reused; does not establish the full strategy |
| Reference only | 155 | Catalogue/learning reference, not a runnable implementation |
| Unsupported market or data | 289 | Requires unconnected instruments, institutional infrastructure, point-in-time alternative data, option chain, multi-leg execution, etc. |
| Excluded from execution | 10 | Abusive/predatory execution or regulated wagering concepts retained as reference names only; no routing or operational logic implemented |
| Total | 500 | No automatic promotion or real order authorization |

There are **not** 500 trained, backtested or deployable strategies. The
catalogue includes mathematical theorems, models, execution tactics,
portfolio methods and hypotheses as different roles; mathematical martingale
representation is a reference, never loss-recovery/martingale sizing. Product
scope remains existing MT5 and Binance Futures; stocks, options, exotics,
DeFi, bonds, other brokers and institutional HFT are not silently enabled.
For any implementation, acquire the actual product data, specify exact
causal rule, costs and independent governor, test separately, then assess
holdout and forward evidence. No duplicate strategy engine or confidence
votes simply because several entries share one feature.

Packaged resource: `src/ict_smc_quant/resources/strategy_catalogue.json`.
Importer: `scripts/import_strategy_catalogue.py`, schema source/group/item/
name/description JSONL. Existing strategy registry exposes cached status,
index and named/family/component lookup. HCIDM assessment gets summary and
Trading Strategy panel has searchable concept/stage catalogue; source
descriptions are not instructions. Wheel package includes the full resource.

## Premium, equilibrium, discount and PD arrays

Previously the structure descriptor used the rolling range midpoint. This is
not necessarily a confirmed dealing range. Keep the existing confirmed pivot
detector: pair the most recent directional confirmed swing endpoint and
preceding opposite pivot, with a neutral mapping fallback when structure has
no direction. Mark current close, discount (lower half), equilibrium (50%),
premium (upper half), 0.618/0.705/0.786 retracement OTE levels using existing
OTE calculation. A close outside range or a confirmed opposite-side breach
invalidates the range for entry review. Unavailable/ambiguous swing does not
manufacture levels. Equal-to-midpoint is not a long or short basis.

Use the existing validated FVG/order-block lifecycle, not another detector.
Annotate only remaining fresh or touched zones as discount, premium,
cross-equilibrium or outside; do not truncate crossing zones to force a
match. Buy review requires bullish confirmed structure and bullish active
discount array, entry strictly below equilibrium, protective stop outside
original zone. Sell is symmetric in premium. Optional OTE filter requires
entry within retracement band; no capital or stop-loss override. With
`require_pd_array=True` or `require_ote=True` the guarded paper runtime
checks this before the forecast and withdraws pending incompatible intents.
Baseline scanner and no-martingale governor unchanged. A PD array is a
mechanical level/entry hypothesis, not a guarantee of price direction.

Top-down D1/H4/H1/M30/M15 display shows PD status, dealing low/mid/high and
latest close location. Existing historical chart has latest-observed
premium/discount shading on the right as of the last closed bar, not levels
known throughout historical window. No live chart or broker quote claim.

## Actual tests

- Bundled BTCUSDT M15 historical fixture: last observation H4 mapped range
  46,103.8–50,669.7 (EQ 48,386.75), M15 49,663.2–50,080.5
  (EQ 49,871.85); D1 and H1 range broken, so no assumption of all-frame
  alignment. Historical observations are not current prices.
- Last 288 closed M15 observations (96-bar causal input): 216 mapped,
  72 broken ranges; 945 existing valid-zone review **instances** (same
  zone may recur, not independent trades), 88 PD-qualified and 14 OTE-
  qualified instances. This measures filter selectivity only, not fills,
  win rate, expectancy, or independent profitability. Relate this to
  fresh development data before locking a separate holdout.
- 575 full Python regression tests passed, compile and dependency
  consistency passed. Wheel resource included. Frontend production
  build passed. Extended live-loopback browser smoke passed all 19
  cockpits, searchable catalogue, PD display, keyboard/mobile and failure
  controls; exact-head Windows CI pending.
- No actual MT5 trade, profitable-forward evidence, or live route. Prior
  exact head d11d0029a8c4062eb86a6e46fa1db19749eae913 passed all required
  workflows; quarantined optional media still separate. Milestone 7
  efficacy remains open; 6/9 major work packages complete.
