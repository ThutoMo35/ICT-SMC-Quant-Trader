# Expanded top-down, timing, opening-range and economic-event context

This is a substantive improvement within milestone seven, not an automatic
profitability pass. Milestone seven's locked historical challenger failed
holdout and remains unpromoted. Required CI at prior head
586b01e129f480684e69b0deda4e37c9061e00c8 passed; optional media quarantined.

## Implemented in existing workflows

- Native closed D1/H4/H1/M30/M15 candle open/close/high/low alongside the
  existing confirmed-swing range and direction. For continuous Binance UTC
  markets use complete aligned aggregation; FX/CFD needs correct native
  broker timeframe and verified session boundaries. Stale or missing
  series remain marked as such. Daily bias is an observed structural trend,
  not a forecast.
- Shared indicative session clocks for Sydney (08:00), Tokyo (09:00),
  London (08:00), New York (08:30), local IANA timezone, first two M15
  opening candles. Retain each range high, low and midpoint immediately
  once both candles are closed and available, not only at a breakout.
  State includes forming, missing, inside, one-close unconfirmed breakout,
  two-close acceptance above/below, high/low sweep rejection, ambiguous
  double sweep, closed window, discontinuity. Three-hour study window,
  not a verified venue holiday/exchange calendar. No forward inference from
  a mere wick or first unconfirmed breakout. Existing session matrix uses
  the same clock definitions.
- Intraday cycle proxies: range building, liquidity raid, expansion,
  uncertain expansion, plus existing shock/crash/gap/ranging classifier.
  These do **not** establish a validated Wyckoff accumulation/distribution,
  multi-year business-cycle, macro regime forecast or institutional flow.
- Guarded `UnifiedRuntime.cycle(require_precision_entry=True, m1_bars=...,
  higher_timeframes=...)` verifies D1/H4/H1/M15 structural alignment, M30
  agreement, nonconflicting active opening-range bias and a fresh matching
  closed M1 scanner setup **after** M15 confirmation, with >=41 contiguous
  M1 bars; stale, premature, conflicting, missing, neutral or unaligned
  inputs abstain before model invocation and withdraw pending simulated
  entries. It cannot override independent risk, forecast or zone validation.
  Preserve protected M15 baseline and existing demo/live restrictions.
  The historical task and chart table now expose marks and session state;
  native M1 feed plumbing exists in MT5 history collector but actual local
  terminal and autonomous selection/fill testing are not connected.
- Economic calendar observation: normalized Impact release snapshot and
  per-asset currency/country coverage, actual-versus-consensus numeric
  surprise only when released by receipt time, timestamp/coverage/count/
  duplicate checks, conservative local high-impact name proxy, unknown
  severity not low, no automatic bullish/bearish prediction. Any relevant
  event within ±30 min blocks the optional paper macro review gate; stale,
  future, incomplete and unknown country inputs also block.
  `require_macro_evidence=True` reviews the supplied `macro_calendar` packet
  before forecasting. All receipt outputs remain calendar_verified=False
  and live-clear=False; this is provider observation, not authentication,
  complete news/security coverage or actual broker permission.
- Daily plan reads explicitly named `macro_calendar_snapshot.json` in
  configured ICT_SMC_DATA_DIR, alongside prior paper observation, size
  bounded and no final-component symlink. Packet shape:
  `{"provider":"impact_economic_calendar","retrieved_at":"...+00:00",
  "requested_countries":["US","EU",...],"data":<exact provider response>}`.
  Native UI displays observations and actual/forecast/surprise. The prior
  **unverified calendar abstention remains** until an authenticated
  authoritative calendar and actual account evidence exist. No autonomous
  local connector refresh without supported source/connection; no
  hard-coded API key. Maintain separate prospective read-only observation.

## Real input diagnostics

- Binance public USD-M kline MCP 65 BTCUSDT M1 bars 2026-12-25 23:00 UTC
  to 2026-12-26 00:04 UTC; normalized hash
  874b30c544e34adb4396bc36d64548dc40d5eba24d2861cdb4fd3671c1cc69cc.
  All four complete M15 aggregates matched bundled fixture OHLC exactly;
  same-exchange cross-access validation, not independent venue prices.
  At 00:05:02 UTC, D1/H4/H1/M30/M15 high/low were available, latest M1
  did not produce a trigger; top-down bias unqualified and system abstained.
  Weekend study-window state correct. No actual fill or precision-entry
  profitability claim. Assumed historical receive times as before.
- Impact Economic Calendar response observed 2026-12-28 18:34:33.238 UTC
  (requested Dec28-Jan3, US/GB/EU/JP/AU/NZ/CA/CH): 76 releases, 61
  EURUSD-country-relevant, zero in ±30-minute observation window; source
  normalized snapshot SHA256
  9a9e0763c18cd402bc163cf9936c5377688cd6602a95b329e29c18f0d9ac1537.
  Impact reports FOMC minutes Dec30 19:00Z (21:00 CAT). TipRanks returned
  22 high/medium results, FOMC Minutes marked High with the same displayed
  clock; TipRanks timestamps had no explicit timezone so not treated as
  independent time certification. Dec28 Dallas Fed manufacturing actual
  -1.9, Impact consensus 5 vs TipRanks 6.5; record disagreement, not
  consensus or directional forecast. Initial claims consensus also
  disagrees (189 vs 185). FMP macro calendar endpoint failed validation.
  Impact also returned historical response measurements for this Dallas Fed release: EURUSD +5 pips, GBPUSD +9 pips, USDJPY -6 pips after five minutes. EURUSD release-window broker-panel median worst spread 1 pip, panel max 10 pips (normal median 1 pip). These are single-release panel measurements, not our broker fills, causal proof, or a forecast. These are provider facts observed at the stated time, subject to revision;
  no raw provider feed redistribution. No live trade permission.

## Verification

67 focused tests passed including session state before breakout, missing
opening candles, sweep/acceptance distinction, M1 chronology, M30 conflict,
macro release surprise availability, stale/wrong-country/count errors and
runtime fail-closed preforecast gates. 563 full Python regression tests;
compile and dependency consistency passed. Frontend production build passed. Actual loopback Chromium browser passed all 19 cockpits including M30 and opening-range display, real calendar receipt FOMC note, keyboard/mobile and failure controls. Exact-head Windows CI remains pending. No actual
MT5 demo order, profitable strategy promotion or live route.
