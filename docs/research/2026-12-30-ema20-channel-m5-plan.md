# Predeclared EMA20 high/low/close mean-reversion challenger, M5

Owner supplied a textual description on 2026-12-30. The original video
was not independently inspected here; source is the provided text, not
a verified trading record. No $10,000 claim, no proof of profit,
no broker or demo orders. Proposed standalone **tester-only** MQL5
implementation can be considered after reference replay parity and
requires local MetaEditor/MT5 Strategy Tester verification.

## Dataset and holdout

Targets: EURUSD, GBPUSD, USDJPY, USDCHF, USDCAD, AUDUSD, NZDUSD,
XAUUSD, WTI and NASDAQ-100 (exact source/venue instrument mapping
must be verified independently, never silently substitute an ETF or
futures contract). Calendar window [2024-01-01, 2026-01-01) UTC;
731 days. Development [2024-01-01, 2025-05-26), 511 days; lockbox
[2025-05-26, 2026-01-01), 220 days (30.1%). These dates are a
predeclared candidate test, not evidence of available coverage, nor a
claim that the broader historical period was never viewed in another
strategy. No reading final lockbox values until code, data/coverage
rules, friction assumptions and base/variant definitions are frozen.
If prior M5 outcome evidence overlaps the lockbox, disclose and use
a new predeclared independently eligible period/prospective test.

Prefer exact broker export, separately validate quote coverage and
specifications. Else candidate source
[Dukascopy historical export](https://www.dukascopy.com/swiss/english/marketwatch/historical/)
and existing `tick_data.py` parser; independent archive crosschecks
where available. MT5 [CopyTicksRange](https://www.mql5.com/en/docs/series/copyticksrange)
provides real bid/ask history when accessible. Verify timestamps,
gaps, bid/ask integrity, duplicate/source sequence, trading calendars,
tick scale, instrument specs, source checksums and actual date coverage.
Existing user archive contains D1 data, not proof of two years of M5;
do not infer M5 from daily bars. Obtain public development data in
bounded batches; confirm coverage before requesting holdout. If only
M5 OHLC available, any stop/target same-bar conflict resolves stop-first,
report unknown execution/coverage rather than claiming tick parity.
Missing market or incomplete coverage remains unqualified.

## Frozen candidate rules and ambiguity resolution

Use observed bid M5 bars for indicators and formations. EMA span 20
on each of high, low, close, alpha 2/21, initialized with first 20
complete contiguous bars; require at least 100 warmup bars, reset
on unverified gaps (no synthetic prices). Define upper U, center M,
lower L, using each candle's own closed EMA values. Strict wick-based
inside or outside bars (no equal boundary). Bullish red then green;
bearish green then red; doji neither. For long both candles entirely
below respective L; short both above respective U. Signals known only
after second candle closes. No overlapping entries, one position or
pending per instrument; pending only the immediately following M5
interval, no execution in signal candle. No entry when executable
entry already reaches or exceeds target in the trade direction.

To translate the chart bid levels into a fixed pending-price hypothesis,
use one verified minimum tick as buffer. At signal close capture
valid spread; buy-stop price = signal bid high + tick + that spread
(Ask activates); sell-stop = signal bid low - tick (Bid activates).
Long hard stop = signal bid low - tick, tested at Bid;
short hard stop = signal bid high + tick + signal-close spread,
tested at Ask. Reject unavailable/nonpositive stop distance, invalid
spread/specification, or target not on profitable side; max spread at
decision AND trigger must not exceed 20% of initial stop distance.
Buffer and maximum spread are explicit original ambiguity resolutions,
not necessarily the video creator's exact implementation. Later
calibration is a separate development challenger, never final holdout
optimization. No touching actual orders, even if the user has a demo
account. For protective gaps use observed adverse executable price,
not imaginary stop-price fills.

The initial M target is frozen from signal close and updates only
on each subsequent closed M5 candle's available EMA20-close. Never
apply later M to earlier quotes. Long liquidation Bid >= target,
short liquidation Ask <= target; use observed executable quote,
apply costs, stop-first if both conditions simultaneously true.
When updated target is already crossed, exit at first available
executable quote, not retroactive target. No widening stop; pending
expires at end of next bar. Missing/crossed quote data or unknown
exit must be counted unresolved; do not discard losses. Explicit
censoring at development/holdout boundary with no position crossing
between evaluation windows; report remaining open exposure separately.

## Friction and risk

Report gross and net P&L/intended R using actual spread (not charged
twice), separately documented commission, slippage, swap/funding
if carried, and a repeat stress with two times spread/slippage.
When actual venue costs are unavailable, use explicitly labeled
hypothetical round-trip extra costs 6 and 12 bps beyond quote-side
spread; do not call these broker-calibrated. Recompute executable
side and fills under stress. Position-sizing fixtures use maximum
0.5% equity risk as our conservative reference, never above user's
3% ceiling; preserve stricter independent hard governor. Real lot
size, tick value and conversion require verified broker facts. No
martingale or risk increases after losses. Without valid specs,
report normalized R only and do not claim broker-equity P&L.

## Fixed independent variants

Base plus four one-change variants only: (a) remove red/green condition;
(b) apply confirmed H1 close versus EMA50 using only H1 bars closed
and available by M5 signal, long above/short below; (c) London or New
York session using the existing DST-aware `temporal.py` session logic at
signal and trigger; (d) intended target distance at least initial
stop distance. No combining variants or choosing per-asset magic values
on the lockbox. Compare with plain channel condition and existing
protected scanner benchmark only when compatible evidence is available.
Log all attempts, conflicts, cancel/expiry, rejected trades, gaps,
outcomes and unresolved boundaries. Preserve one candidate per scope.

Qualification: unchanged held-out profit factor >1.2, >=200 closed
trades per instrument, positive net expectancy under realistic friction
and stress, existing stricter D4 risk/independent validation gates
remain applicable; no demo recommendation unless all satisfied. Report
trade count, win/loss/flat, win rate, average net R, PF with undefined
status, drawdown, equity curve and risk metrics if valid, costs/coverage,
matched base/variant and discovery vs final performance. No fabricated
statistics. A failed, underpowered or missing-data test means no
promotion, not threshold adjustment. Actual forward/shadow evidence
must be independent even if historical candidate qualifies.

Implementation target: extend canonical indicator/strategy registry,
source coverage, quote-side historical replay and risk/metrics modules;
avoid duplicating the protected scanner and use original tests for
strict boundary/wick conditions, next-bar expiry, two-sided protective
events, gaps and target-clock causality. Standalone MQL5 tester-only
artifact after Python reference and native parity; no routing or
account manipulation, no installation on owner's PC. Preserve
D-drive preference for later authorized local test setup.

Status: specification registered before data acquisition or evaluation;
no strategy code yet written, no data acquired for this experiment,
no backtest or fills.
