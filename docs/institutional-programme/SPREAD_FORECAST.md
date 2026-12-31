# R1 cost-first intelligence — measured bid/ask spread tails (v0.3.51)

[Institutional research crosswalk](QUANT_KNOWLEDGE_SUPPLEMENT_2026-12-31.md)
motivates predicting high trading friction before risk reservation. The
prior existing `FXFrictionEvidence` used one observed spread, explicit
commission/adverse swap/slippage and a 2.5× gross lower-bound hurdle.
No OHLC-range estimate is substituted for observed bid/ask.

## Implementation

The new spread skill wraps the existing immutable `TickQuote` with
venue, real receipt timestamp (where supplied) and explicit receipt
basis. It validates scope, monotonic UTC event chronology, noncrossed
positive prices, and availability. Each event's spread in mid-relative
bps is duration-weighted until the next event or a fixed maximum gap
(maximum 60 seconds). UTC 15-minute windows require all 900 seconds of
covered duration; partial or stale windows have no mean, high quantile
or last-spread estimate. No next-window quote is backfilled; window
evidence matures only after its close and all contributor receipts.
Archive event-time receipt assumptions are labeled separately from
observed receipts and cannot satisfy the prospective/hybrid paper gate.

The horizon label is the maximum of each constituent complete window's
duration-weighted 90th-percentile spread. Predictions are issued at the
aligned bar boundary from mature, non-overlapping historical horizon
groups on that issuance grid. The latest complete window must end at
issuance; a minimum 20 matched session targets is required. The
session-conditional historical Q90, all-session historical Q90 and last
spread are explicit counterfactuals; existing indicative DST-aware
session labels are reused. Missing session history is unavailable, not
an inferred zero. Inputs, target groups, source checksums and parameters
are content-bound to a local forecast evidence fingerprint, not
independent provider attestation.

`FXFrictionEvidence.spread_forecast` or the explicit
`require_spread_forecast=True` runtime gate can only add the amount by
which the larger of the two forecast Q90s exceeds the current measured
spread. The all-session control is retained conservatively, without
declaring the session method superior. Fees, swaps, slippage/gap
reserves and the 2.5× hurdle remain unchanged; an invalid/missing/stale
required or supplied forecast blocks new simulated entry. The policy
identity records method, source and receipt basis. This is a local
caller observation, not authenticated broker quote evidence. No order
permission, wins, promotion, fee estimate, volume, fills or direction
is derived from the spread model. Existing unselected runtime profiles
retain prior behavior; actual broker commissioning remains separate.

## Prior-viewed real quote development comparison

The new Dukascopy endpoint probe returned HTTP 503; no missing archive
was reconstructed. The existing reviewed HistData EURUSD tick archives
were used strictly as previously viewed development data. Exact
archive and clock-review hashes are checked by the replay script;
timestamps follow that reviewed archive interpretation. True
receipt timing is unavailable, so event time is a research assumption
only. January 22–31 UTC and July 1–11 UTC, 2024, were frozen before the
new evaluation. January history and only already-mature July windows
inform each July prediction. All evaluation targets are
non-overlapping; gaps and unavailable forecasts are counted separately.
No sealed or actual forward dataset was opened or tuned.

Run:
```
python scripts/spread_forecast_development.py <reviewed-EURUSD-archive-folder> spread-development.json
```
The attached machine-generated evidence in
`docs/research/2026-12-31-spread-forecast-development.json` is the
descriptive paired result. Pinball loss is in basis-point units; lower
is better; coverage is the fraction of upper bounds covering their
observed targets (nominal 90%, not statistical certification).
The session-conditioned challenger did not beat its simple all-session
Q90 control on pinball loss. Both quantile controls substantially
outperformed the last-spread point baseline for this high-tail objective
on this prior-viewed archive. Excess coverage suggests conservatism;
we did not optimize or select a trading strategy using these results.
This is a cost forecast evaluation, not trade P&L or deployment evidence.
