# Trading knowledge, execution policy and learning audit — 2026-12-28

## What the system actually knows and does

| Layer | Implemented | Evidence and limitations |
|---|---|---|
| ICT/SMC | Protected ERL/IRL sweeps, FVG and BOS continuation and CISD displacement proxy | Pattern recognition, not demonstrated profitability; CHoCH/QM/order-block overlays are descriptive proxies |
| Top-down | Closed D1/H4/H1 structural agreement, M15 direction confirmation | Optional guarded runtime path; conflicting, neutral, stale or missing timeframes abstain; FX needs native verified session history |
| Trading knowledge | Strategy/theory registry, indicator features, regime/shock classification, CRT/ORB, order-flow diagnostics and impact model | Registry entries and neural architecture names do not imply trained models, accurate forecasts or executable strategies |
| Forecast/intelligence | Scope-specific estimates, provenance timestamps, conservative net expectancy, conflict rejection | Mirrors and memory are shadow-only; the six historical BTC evaluation folds did not establish positive cost-adjusted edge |
| Hard risk governor | Independent reservations, equity/daily-loss/drawdown/margin/leverage limits, freshness, kill switch, non-martingale, fill-time revalidation | Local simulation only; in-memory state must not be mistaken for restart-safe broker reconciliation |
| Execution | Instrument-scoped quote processing, limit/market simulation, expiry, invalidation, SL/TP, trailing and breakeven, costs, adverse stop gaps | Full-fill simulation; not actual venue order queues, partial fills, order rejections, slippage distributions, funding, swap or cross-currency settlement |
| Account connection | Read-only adapter and diagnostics | Actual MT4/MT5 installation, account contract and permissions require broker-specific tests; no real or demo orders transmitted |
| Daily plan | CAT session clock, watchlist, dated market evidence and conservative no-trade reasons | No automatic entry on unverified calendar, stale receipt or absent proven expectancy |

## Learning weakness fixed

Prior outcome aggregation counted correlated intraday trades as independent evidence and pooled setup types, directions and horizons. The same trading session could produce an apparently large sample with little independent information. The existing continuous-learning path now separates instrument, venue, strategy, regime, timeframe, version, setup, side and horizon. It groups completed outcomes by UTC day, applies recency weights and shrinkage, reports effective day sample size, a conservative dispersion penalty and a dated learning curve. A thousand same-day simulated profits cannot qualify as independent evidence. These are descriptive daily blocks, not IID observations or a calibrated confidence interval; interday dependence remains. No learning output authorizes execution, raises sizing after losses or promotes a strategy.

## What remains unproven

1. Point-in-time market data with bid/ask, fees, funding/swap and native session calendars, including data validation and revision provenance.
2. Walk-forward positive net edge against frozen baselines, with untouched forward windows, realistic execution and adjustment for multiple testing; preserve abstention and no martingale.
3. Durable outcome/forecast attribution and rejected-setup counterfactuals, calibrated forecast scores, drift and rollback with independent model approval.
4. Venue-specific quantity, tick, margin, fill and reconciliation contracts, persistent risk reservations, recovery and idempotency; verified only in paper/simulator until independently authorized.
5. Repeat prospective paper observations with immutable decisions and real market quotes; report realized results separately from hypothetical backtests.

The system is broad in terminology, narrower in executable knowledge, and not yet demonstrated profitable. The safest improvement is to measure its learning and refuse unsupported trades rather than proliferate indicators or claim that a model is intelligent because it contains many modules.
