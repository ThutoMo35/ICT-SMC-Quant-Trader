# Market key-level detection and analytics (v0.3.50)

The existing `structure_context.structure` already detects closed
confirmed swings, external rolling highs/lows, premium/discount ranges
and validated zone lifecycle. The top-down review already reports the
latest closed D1/H4/H1/M30/M15 candle highs/lows and session opening
ranges. Previously, there was no single deduplicated, ranked price-level
map with distance and reaction analytics.

This change reuses those exact observations, not a second strategy
scanner or an execution signal:
- Most recent ten confirmed highs and lows per qualified timeframe,
  with each pivot's local-neighbor receipt cutoff, plus prior rolling
  range edges and latest completed candle extremes.
- Confirmed dealing-range equilibrium (when mapped), boundaries of up
  to twelve latest active validated FVG/OB zones (mitigation respected).
- First two completed M15 session opening candle extremes from the
  existing session receipt, retaining the session name.
- Same instrument and venue, no stale/warmup/discontinuous higher-frame
  votes; a qualified continuous M15 window is required for current
  reference close and ATR. No forward or still-open candle is accepted.

A level groups source prices into a complete-link band no wider than
0.1 × the known M15 ATR at the **review**; a chain of nearby prices
cannot create an arbitrarily wide group. Exact duplicated source
receipts collapse. Higher-timeframe labels, source types, roles, and
origin/availability times remain inspectable in each group. Structural
rank is ordered by number of timeframes, distinct timeframe/origin
pairs, observed touch bars and distance; those are descriptive
confluence, not independent models or a win probability. The same
candle appearing as rolling high and pivot does not count as two
origins. Nearest levels above and below the reference close are found
over all groups; the bounded report contains the top 32 ranked groups
and the UI shows the first 12 plus nearest levels. Distance in ATR and
bps, touch bars and observed eligible bars are separate.

Historical reactions are assessed only on the latest contiguous 41
observed M15 bars whose **open** is not before every contributing
source's availability. The level-band width is calculated at the
review, so reaction counts are retrospective descriptions, not a
backdated signal or a forward result. A wick crossing the band and
closing back outside on its opening side is a sweep proxy; a test
without crossing is a rejection; an open on one side/in the band and
close beyond the opposite edge is a close break. A candle opening in
the band and traversing both edges is labeled two-sided/ambiguous.
No intrabar order, institutional stop placement, actual fills or
probability of profit is inferred. A newly confirmed group may have
zero eligible history, which is distinct from a failed reaction.

The existing top-down brain and task result expose
`market_key_levels`, and APEX **Trading strategy → top-down analysis**
renders a ranked table. Existing direction, precision, session and
risk qualification rules remain intact. Native broker freshness,
weekly/monthly levels without verified timeframe data, tick/DOB
microstructure, broker order authority and profitable level-based
execution are not claimed. The feature does not automatically change
entry, stop, target, leverage or position-size policy.

Historical bundled BTCUSDT fixture produced 49 grouped levels (32
reported) across D1/H4/H1/M30/M15. This is not a current market quote.
It is a descriptive diagnostic, not evidence of profitable trading.
