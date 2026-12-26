# Retail and Institutional Trading Theory Layer

## Purpose and boundary

This module adds reusable, research-only diagnostics for retail behaviour,
institutional market microstructure and shared quantitative finance. It does
not claim that all named concepts are mathematical theorems. The catalogue
classifies each item as a theorem/model, empirical effect, statistical null,
or testable hypothesis. A model's assumptions must be recorded with every
estimate; no result is a standalone trading instruction.

No broker, account, position, or order API is used. Nothing changes the
protected ICT/SMC baseline, HCIDM reasoning authority, independent hard risk
governor, or demo-first/live authorization boundary.

## Implemented diagnostics

| Family | Method | Output | Important limitation |
|---|---|---|---|
| Retail | Closed-trade gain/loss mix proxy | gain rate, loss rate, difference | Not canonical PGR/PLR; held winners/losers are required for the full disposition effect |
| Institutional | Kyle-style lambda | OLS price-change response to signed volume, R² | Association, not causation; requires consistently signed trade flow |
| Institutional | Amihud illiquidity | mean/median absolute return per dollar volume | Daily-style proxy; zero-volume rows are excluded and counted |
| Institutional | Square-root impact | \(Y\sigma\sqrt{Q/V}\) | \(Y\) must be calibrated by instrument, venue and horizon |
| Institutional | Almgren-Chriss-inspired schedule | equal or simplified front-loaded slices | The positive-risk-aversion schedule is an approximation, not the full AC optimizer |

## Catalogue for the wider system

### Retail behaviour
- Prospect theory: reference-dependent valuation of gains and losses.
- Disposition effect: tendency to realize gains more readily than losses.
- Overconfidence/excessive trading: test turnover, forecast calibration and
  net performance; do not infer a trader's mental state from candles.
- Herding and attention effects: require participant-level or defensible
  attention/order-flow observations.

### Institutional market microstructure
- Kyle model/lambda: information and liquidity reflected in price response to
  signed order flow.
- Glosten-Milgrom/adverse selection: spread decomposition where quote/trade
  data supports it.
- Almgren-Chriss: execution scheduling balances market impact and inventory
  risk.
- Square-root metaorder impact: empirical scaling relation, not a universal
  law.
- Amihud illiquidity: low-frequency price-impact proxy.
- Order-book imbalance and microprice: require reliable depth snapshots.
- Market microstructure invariance: cross-market scaling hypothesis requiring
  empirical calibration.

### Shared quantitative and portfolio theory
- Efficient-market and random-walk/martingale benchmarks.
- Bayes decision theory and probability calibration.
- Kelly criterion as a sizing benchmark only; it never overrides hard risk.
- CAPM and multi-factor exposure models.
- Mean-variance and risk-parity portfolio diagnostics.
- EWMA/GARCH conditional volatility models.
- Extreme-value tail-risk methods.
- Multiple-testing and false-discovery control for strategy/pair discovery.

## Integration contracts

- Inputs must be finite, aligned, time-synchronized and tagged with venue,
  instrument, timeframe, units, source and event/receipt timestamps by the
  upstream canonical data layer.
- Signed volume conventions must be explicit and stable across adapters.
- Missing depth, participant classification, option-chain or funding data
  must remain missing; do not synthesize institutional/retail labels.
- Estimates are versioned and evaluated walk-forward after transaction costs.
- Candidate discoveries are hypotheses until validated on a genuinely unseen
  holdout with multiple-testing controls.
- Model output is advisory. Only the independent risk governor may authorize
  execution, and this module has no execution interface.

## References

- Kyle, A. S. (1985). Continuous auctions and insider trading. *Econometrica*,
  53(6), 1315–1335.
- Almgren, R., & Chriss, N. (2000). Optimal execution of portfolio
  transactions. *Journal of Risk*, 3(2), 5–39.
- Amihud, Y. (2002). Illiquidity and stock returns: Cross-section and
  time-series effects. *Journal of Financial Markets*, 5(1), 31–56.
- Glosten, L. R., & Milgrom, P. R. (1985). Bid, ask and transaction prices in
  a specialist market with heterogeneously informed traders. *Journal of
  Financial Economics*, 14(1), 71–100.
- Kyle, A. S., & Obizhaeva, A. A. (2016). Market microstructure invariance:
  Empirical hypotheses. *Econometrica*, 84(4), 1345–1404.
- Odean, T. (1998). Are investors reluctant to realize their losses?
  *Journal of Finance*, 53(5), 1775–1798.
- Kahneman, D., & Tversky, A. (1979). Prospect theory: An analysis of decision
  under risk. *Econometrica*, 47(2), 263–291.

These references motivate models and empirical tests; they do not establish
that a specific edge exists in BTC, FX, metals, CFDs or any particular venue.
