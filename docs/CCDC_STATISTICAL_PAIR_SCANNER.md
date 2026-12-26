# CCDC Statistical Pair Scanner — source-video specification

## What the supplied video actually shows
1. Pairs trading in related/same-sector instruments and spread construction/subtraction.
2. Returns after costs and a holdout dataset the model never saw.
3. Implied-volatility smile/skew by strike, contrasting observed IV with the flat-volatility Black–Scholes assumption.
4. Value-at-Risk backtesting by counting realized breaches against a VaR line.

The clip does not name formal mathematical theorems. This implementation names the established tests it actually uses rather than attributing unnamed theorems to the video.

## Central tendency and dispersion
The CCDC spread summary now includes arithmetic mean, median, mode (including multiple modes), geometric mean, harmonic mean, weighted mean when explicit observation weights are supplied, symmetrically trimmed mean, and midrange. Standard deviation remains a separate dispersion measure.

Geometric and harmonic means are returned as undefined (None with an explicit status) if any observation is zero or negative; this is expected for a signed residual spread. Weighted mean is omitted unless weights are supplied. Mode uses exact numeric equality and returns an empty tuple when no value repeats. The trimmed mean removes the configured fraction from each tail (default 10%, rounded down to a whole observation count).

These are descriptive summaries, not interchangeable estimators. The spread z-score continues to use arithmetic mean and population standard deviation for compatibility; changing its centre is a separately testable future option, not an implicit behaviour change.

## Mathematics and limitations
- Log-price hedge spread: s[t] = log(P_A[t]) - beta*log(P_B[t]); OLS beta here is a full-sample diagnostic and MUST NOT be used as a causal live estimate.
- Pearson correlation uses synchronized log returns. Correlation is association, not causation and not proof of cointegration.
- Engle–Granger-inspired residual ADF(1) t-stat screen with approximate critical cutoffs. It is not a formal MacKinnon p-value; formal inference and multiple-testing correction remain required.
- Spread z-score and AR(1)/OU-style half-life proxy identify candidate divergence/reversion, not a trade.
- Implied-volatility smile summarizes supplied option IV by strike/spot moneyness. No option chain is fetched. Do not apply it to spot/perpetual instruments without actual options data.
- VaR exception count and Kupiec unconditional-coverage likelihood-ratio test (chi-square 1 df). This does not test exception clustering; Christoffersen conditional-coverage/independence testing is a follow-up.

## Candidate symbol discovery (NOT measured/live results)
MT5: EURUSD/GBPUSD; AUDUSD/NZDUSD; XAUUSD/XAGUSD; US500/NAS100.
Binance USDⓈ-M: BTCUSDT/ETHUSDT; SOLUSDT/AVAXUSDT; BNBUSDT/ETHUSDT.
Validate instrument availability/specifications, quote/contract compatibility, synchronized closed bars, liquidity, spread/slippage/funding/swap, rolling beta/correlation stability, cointegration, half-life and unseen out-of-sample net economics before ranking.

## Validation and safety
Synthetic deterministic fixtures only; no real market performance claim. Research-only module with no broker/network/account/order API. It does not modify the ICT/SMC baseline, HCIDM reasoning authority, independent risk governor or live/demo permissions.
