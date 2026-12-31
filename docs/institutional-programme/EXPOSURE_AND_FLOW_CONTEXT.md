# Delta/gamma exposure and order-flow reversal context (F45)

Audit at v0.3.54: true aggressor footprint and a standalone absorption
predicate already existed; the latter was not consumed by the footprint.
No executable options-chain DEX/GEX or trade-flow exhaustion detector
was found. This change extends these two existing context pathways,
not the strategy registry or trade authority.

## Options sensitivity

For a single linear, quote-currency underlying, each listed option
has multiplier M, underlying price S, long-option delta d and gamma g
(per underlying price unit), and contract count n:

- Delta-equivalent notional: n M d S.
- Gamma exposure: n M g S² × 0.01, the approximate change in
  delta-equivalent notional **at fixed S** due to a 1% underlying move.
  This is not gamma P&L, not the total derivative of delta notional.
- Using unsigned open interest, report gross absolute delta and gross
  gamma by strike/expiry and total. Every open contract has a long and
  short party; this is a one-sided gross sensitivity convention.
- Separately report net signed inventory only when the caller supplies
  a complete signed inventory; identity/position ownership is not
  independently attested. Do not label it dealer exposure.

Consumer requires source/scope, positive underlying and multipliers,
valid long-option Greeks, unexpired contracts, explicit linear contract
convention, synchronized snapshot, UTC receipt times, complete caller-
reported chain, distinct IDs/economic contracts, Greeks no older than
15 minutes and OI no older than four days. These are conservative fixed
review policies, not optimized parameters. Missing, stale or partial
chains do not return a zero exposure or guess opposing call/put dealer
signs. Snapshot hash is canonical local integrity, not provider
authentication. No inverse/quanto conversion or spot-FX mapping.
The runtime publishes optional options context alongside existing
positioning observations and includes it in paper evidence digest.
Provider-specific chain acquisition, underlying/venue mapping,
independent coverage and actual dealer inventory remain unverified.

Primary references:
- [CME Delta](https://www.cmegroup.com/education/courses/option-greeks/options-delta-the-greeks)
- [CME Gamma](https://www.cmegroup.com/education/courses/option-greeks/options-gamma-the-greeks)
- [Cboe 0DTE market impact analysis](https://www.cboe.com/insights/posts/volatility-insights-evaluating-the-market-impact-of-spx-0-dte-options)

## Absorption and exhaustion

Existing footprint.py checks scope, receipt availability, duplicate
IDs, known aggressor sides and caller-provided window completeness.
It now attaches one reversal_context using reversal_features.py and
the existing absorption predicate. Split the requested closed window
into equal time halves, require at least three prints per half with
unambiguous boundary prices, minimum volume, a prior displacement
of at least two bins and directional delta ratio >= 0.6. Latest
half must stay within one bin of the prior directional extreme and
trade in a range no wider than one bin with same-side net aggression.
Strong continued volume and stalled price is an absorption candidate;
both total participation and signed pressure falling to at most half
is an exhaustion candidate. Labels identify the aggressive side,
not the passive counterparty. Bin size is not necessarily tick size.
No independent vote, no proof of queue replenishment, no signal from
OHLC or tick volume. Existing footprint and runtime risk authority
are unchanged. These are explicitly uncalibrated diagnostics.
[CME fill quality and depth](https://www.cmegroup.com/articles/2025/reassessing-liquidity-beyond-order-book-depth.html)
explains why meaningful evidence of absorption needs actual
trade/quote/depth and price impact rather than asserted liquidity.

Next: verified exchange options adapter/point-in-time archived chains
with underlying mapping and contract conventions; true trade/quote/
depth receipt histories for matched absorption/exhaustion validation,
sample-size guardrails and friction replay. Add read-only chart
visualization only when real evidence is available. Neither feature
is proven profitable and neither overrides the independent governor.
