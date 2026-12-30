# D4.14: volume-independent geometry challenger, predeclared scope

Independent review found FVG/BOS eligibility changes when identical prices
are relabelled tick vs traded volume. These are different quantities, neither
is a portable eligibility test for a price pattern. Retain the exact protected
scanner and threshold. Expose a separate typed **observation**, not a trade
candidate, using its same unthresholded FVG/BOS geometry and price-only
component total (not a normalized score or probability). Strict gaps and
close beyond prior rolling range, 20-bar lookback, ATR14 and third-candle
scoring unchanged. No change to the displacement candle in this study.
No reduction of production threshold, no volume imputation or trade approval.
Volume semantics remain visible. M15 closed UTC aligned bars only, positive
prices, one series, consistent chronology; restart 20-bar warmup after gaps.
Availability is no earlier than close and receipt of all dependencies.

Fixed development evidence: reviewed HistData EURUSD January and July 2024
archives, previously used for a different EMA20 study, independent of the
bundled BTC review but NOT pristine out-of-sample. Verify both archive and
clock receipts. Quote-side bid OHLC, quote count labeled tick (not traded
volume), exclude bars with any >60s between consecutive quotes within bar or
>60s from boundaries; segment on missing bars. Compare baseline FVG and BOS
separately to all geometry observations, using exactly equal eligible bars.
Volume relabeling for invariance only, never treated as a second sample.
No tuning, no sealed holdout read. Fixed diagnostic: per family, nonoverlapping
observations, conflict abstain, second-next-bar first quote entry (after
confirmation and one full bar), fourth entry-bar last quote exit, no gap
crossing, buy at ask/sell at bid, reverse for exit, use raw quote-side log
return minus 0/6/12 bps hypothetical round trip additional friction. This
is an event study, not the strategy's SL/TP/sizing lifecycle, no deployable
P&L/actual fills. Report sample count, mean net bps, win rate, PF, compounding
and closure drawdown as unit-notional diagnostic; no promotion whatever
the outcome. Do not alter the hypothesis after data evaluation.
