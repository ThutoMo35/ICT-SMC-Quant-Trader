# D4.15: causal FVG displacement candle study

Owner-forwarded review identifies the protected scanner's FVG evidence
candle score using the third rather than middle candle. D4.14 separated
volume-independent geometry and found no robust cost-adjusted edge.
This study isolates the **reference candle**; no change to default
scanner, raw geometry observation, protected setup IDs, portfolio risk
or order eligibility.

Frozen options on exactly the same confirmed strict three-closed-M15-bar
FVG geometry:
1. all price geometry (control; D4.14 FVG observation)
2. third-candle directional displacement (third signed body in FVG
   direction >= 0.8 times ATR14 through that candle)
3. middle-candle directional displacement (same criterion, reference
   candle moved back one bar, ATR14 ending at the middle candle)

Both displacement options require same-direction candle and nonzero,
finite ATR, so only their candle index differs. The directional rule
is explicit for both; third-aligned is not the unchanged scanner
threshold, which uses unsigned current body and volume evidence.
True range is max(high-low, abs(high-prior close), abs(low-prior close));
simple rolling ATR14 includes its reference candle. No future prices
or future ATR, no threshold fitting. Geometry may be observed no earlier
than third candle close AND all required source receipts. Same
strict 20-bar warmup/gap reset and provenance as D4.14. Return
non-executable evidence only, including ratio, direction and pass flag.

Fixed development places/time: HistData EURUSD and XAUUSD January and
July 2024, exact prior archived file and clock hashes. EURUSD geometry
outcomes already viewed (D4.14); gold evaluated previously for a
different EMA20 study, not pristine OOS. Independent of the review's
BTC fixture. No lockbox access, no new parameter choices based on
outcomes. Same quote-quality rule as D4.14 (closed UTC bid M15,
tick counts, exclude >60s gaps within or across bars, gap-separated
warmup). Reuse exact D4.14 nonoverlap replay: second-next bar first
quote entry, fourth entry-bar last quote exit, no cross-gap, bid/ask
appropriate, log returns and 0/6/12bp extra round-trip friction.
Record counts, direction/filter intersections, net mean bps, win rate,
log-return PF/status, unit-notional return/drawdown, and sample coverage.
No actual fill, no SL/TP or governor simulation, no PnL promotion.
All 12 policy/asset/month cells are descriptive, not independent bets.
No further variant search on these windows.
