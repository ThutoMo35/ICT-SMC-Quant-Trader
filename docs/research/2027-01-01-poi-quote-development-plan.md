# Frozen POI quote-side development study v1

Before any strategy evaluation: XAUUSD HistData January and July 2024
only, separate non-overlapping months, verified original ZIP and previous
clock-review hashes from the existing EMA20 matrix. Prior-viewed samples;
no independent holdout or forward-performance claim. No broker-equivalent
session/candle or executable liquidity claim. NASDAQ is deferred until an
independently verified quote source is available.

- Convert the previously reviewed archive timestamps to UTC using the
  existing parser. Store exact source ordering; same-ms or missing sequence
  is invalid. Each month's archive event time is an explicit receipt-time
  assumption, not proof of historical client receipts. No volume inference.
- Define M5 half-open UTC bid OHLC bins, only full bins with observations,
  start/end distances at most 60 seconds and no >60-second internal gap
  or incoming cross-boundary quote gap. No interpolation or weekend
  filling. Use the existing strict UTC aggregation for M15/H1/H4/D1;
  all required M5 bars must be present. UTC D1/H4 are study conventions,
  not native broker trading-day bars; missing warmup is retained.
- All calendar closes of each lower timeframe within each month, including
  inactive/weekend bins, form a deterministic grid, not a count of tradable
  sessions. Independently examine D1/H1, H4/M15 and H1/M5 (never combine
  overlapping pair-level returns). Record missing bin, missing context,
  structural abstention reason, repeated sequence, missing quote,
  protection rejection or overlapping episode. No duplicate trade.
- Use the first unique canonical POI sequence known at the lower close.
  The first quote at or after that close must be within five seconds;
  recompute at its availability, using only already-closed bars. Do not
  retry that sequence later if quote or protection is absent. Midpoint and
  2R protective geometry from existing F63/F64; fixed maximum spread
  2 basis points of the entry midpoint and extra round-trip fee/slippage
  assumption 6 bps, both scenario assumptions and not calibrated broker fees.
- All four frozen scenarios use identical candidate sequences/geometry:
  base (1x spread, 1x extra cost), cost stress (1x,2x), spread stress (2x,1x)
  and combined stress (2x,2x). The first accepted base plan reserves a
  **common fixed episode** for all four through decision+4 lower bars+5s;
  early exit/veto does not free that calendar interval. A first-seen
  overlapping sequence is not retried. Later episodes are independent
  historical counterfactuals, not a continuing broker position/portfolio;
  unresolved positions are not treated as closed or profitable.
- Reuse F65 strict quote-side replay: one lower bar pending expiry,
  quote/receipt gaps and age <=5s, sequence integrity, strict penetration,
  adverse observed stops, no optimistic price improvement. Out-of-month
  quotes are unavailable, so incomplete paths remain unscored.
- Per month/pair report entire grid and counts by outcome, all four
  scenario dispositions, closed hypothetical trades only for own metrics,
  and matched closed intersection across all scenarios for contrasts.
  Report mean net bps/R, win rate and profit factor (null if undefined,
  no losses or no trades). No pseudo-zero returns for no-trade or lost
  coverage. Do not allocate notional, infer account return or select a
  best strategy from these two prior-viewed months. No tuning, promotion,
  order submission or deployment.
