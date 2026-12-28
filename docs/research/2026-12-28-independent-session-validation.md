# Milestone five — independent historical strategy replication

The milestone-four risk-gate build passed all three required GitHub workflows on
7336df11adbaf54da59a7b60f01889017625e2b4; optional-media audit remains failed
and quarantined. Actual MT5 account commissioning is still blocked: only the
cloud host is available; no connected Windows MT5 demo account or verified
broker-account fees, margin and realized fill receipts.

## Method and delivered changes

Replicate the unchanged 15-strategy/session matrix on July–December 2025,
disjoint from the October–December 2026 matrix. The predeclared screen is in
the adjacent protocol file (SHA256
526fc27015d372d7f825e33bdb4063e4b9d80cc90785c0f654fecd5914ede3ad).
All three assets had 17,664 contiguous 15-minute perpetual-contract bars
(52,992 total); 18 ZIPs from Binance's public historical archive matched their
published SHA256s. Each archive URL and checksum, including the normalized
data hash, is retained in the JSON report. No data from the future of the
decision is used for features under the existing replay assumptions.
Same-venue API cross-check: Binance public USD-M kline MCP returned 96 bars
starting 2025-10-01 00:00 UTC for each symbol; all 288 matched all twelve
archive columns numerically. This is a second access path to the same
provider, **not** independent market-price corroboration.

July–September discovery, October–December historical evaluation, one-day
embargo, unchanged entry on the second-next bar open and fourth-bar close.
Screen selects at most one cell on discovery alone: >=100 trades, >=30 active
days, positive mean after 12 bps, PF >=1.2, >=60% positive active days,
positive Sharpe, <=20% closed-trade proxy drawdown. No substitution after
holdout. Report both 6 and 12 bps round-trip cost scenarios. These are
illustrative all-in assumptions, not actual account transaction costs.
Historical funding, bid/ask slippage and true broker execution remain unverified.

Added a repeatable checksum-verified archive loader and discovery-only selector
with tests proving holdout results cannot alter the selected identity. Added
Sharpe, Sortino, Calmar, Kelly, compounded proxy returns and sample sufficiency
status to the existing session matrix (shared existing risk functions). No
changes to deterministic scanner or execution permissions.

| Instrument | M15 bars | Strategy/session cells examined | Discovery-qualified | Promoted |
|---|---:|---:|---:|---:|
| BTCUSDT | 17,664 | 602 | 0 | 0 |
| ETHUSDT | 17,664 | 602 | 0 | 0 |
| XRPUSDT | 17,664 | 598 | 0 | 0 |
| Total | 52,992 | 1,802 | 0 | 0 |

No candidate was selected for confirmatory holdout approval. Descriptive
holdout results (not accepted candidates), at 6 bps, whole-instrument bucket:

| Asset / style | trades | mean bps | win % | PF | Sharpe | Sortino | Calmar | max closed DD | raw Kelly | mean at 12 bps |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ETH BOS continuation | 334 | +3.73 | 48.8 | 1.145 | 1.72 | 2.94 | 5.58 | 11.44% | 6.17% | -2.27 |
| ETH Keltner breakout | 177 | +3.16 | 48.0 | 1.100 | 0.88 | 1.34 | 3.08 | 6.72% | 4.36% | -2.84 |
| XRP validated OB | 178 | +1.48 | 48.3 | 1.051 | 0.42 | 0.78 | 0.63 | 11.95% | 2.32% | -4.52 |
| BTC Keltner breakout | 182 | +0.05 | 46.7 | 1.002 | 0.01 | 0.01 | -0.18 | 7.72% | 0.10% | -5.95 |

Ratios use daily closed mark unit-notional proxies with 365-day extrapolation,
drawdown is closed-trade proxy, raw Kelly is diagnostic and not a position
size. Positive simple mean does not guarantee positive compounded return.
No strategy with >=100 whole-instrument held-out trades had positive mean
at 12 bps. ETH continuation and XRP OB merit hypotheses for development-only
tests of entry fill quality, cost reduction and protective exits; do not retune
on this observed holdout. This is retrospective replication, not prospective
performance, a selection-adjusted significance test, or an account NAV result.

Validation: 551 full regression tests passed, compile checks passed,
dependency consistency passed. Exact resulting commit CI to be checked.
Next: obtain genuine tick/bid-ask and actual execution-cost evidence, test
protective exits on separate development data and lock a new candidate before
a new untouched evaluation. The scheduled prospective paper observation remains
necessary. No order was placed, no strategy was promoted.

Reproduce: download the 18 exact archives and matching .CHECKSUM files listed
in the companion JSON, then run
`python scripts/independent_session_validation.py ARCHIVE_FOLDER OUTPUT.json`.
