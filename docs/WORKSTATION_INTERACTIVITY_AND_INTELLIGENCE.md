# Workstation and intelligence commissioning — 2026-12-28

## Product identity
ICT-SMC Brain is an adaptive quantitative trading and financial intelligence system.
Historical diagnostics, learning and research are supporting subsystems, not the purpose
of the product. Demo trading is the target commissioning stage; the current execution
governor is simulation-only. Live order routing stays prohibited.

## UI repairs
- All nineteen existing nodes have dedicated cockpits; the ICT-SMC core opens HCIDM.
- The graph and searchable, keyboard-friendly control grid navigate the same cockpit.
- Risk, quantitative analytics, model checks, fundamentals and storage reuse canonical
  backend tasks/results rather than disconnected placeholders.
- Read-only historical BTC M15 chart shows up to 192 real bundled candles with range
  selection and OHLCV inspection. Market data exposes timestamped cross-source receipts
  and exchange aggressor footprints, not live prices.
- Seeded Monte Carlo runs on ten synthetic fixture outcomes, 2,000 paths and a fixed
  100-trade horizon; it is not an empirical probability of ruin.
- Polling fetches task summaries or five matching detailed results; invalid responses
  fail closed and command errors persist. Broker credential forms clear passwords,
  retain non-sensitive account fields and disable contract actions without pairing.
- Voice read-aloud is device accessibility only. Multilingual voice commands, signed
  updates, and authenticated macro feeds are unconfigured and reported as such.

## Intelligence assessment
| Layer | Evidence | Readiness |
|---|---|---|
| Data / provenance | strict UTC and closed bars, cross-provider audits, footprint with independent coverage not established | implemented, not a live dual-feed route |
| Market understanding | protected scanner, multi-timeframe context, zones, regime and session gates | validated on historical fixtures; not a demonstrated edge |
| HCIDM | deterministic scoped model evidence, lower net expectancy, conflict handling, case memory | working decision coordination, not general or hyperintelligent reasoning |
| Learning | chronological MLP/logistic ablation and guarded candidate promotion | models have not beaten calibration baseline reliably |
| Strategy efficacy | historical BTC scanner 1,076 trades, 6 bps PF 0.703, net unit-notional -52.45%, negative Kelly | no proven profitable strategy |
| Risk and exits | simulator hard limits, anti-martingale, quote-based protective exits and synthetic tests | simulator only; persistent broker reconciliation missing |
| Broker | MT5 exact demo login/server, symbol/contract metadata, MT4 read-only heartbeat | actual terminal pairing and order lifecycle not verified |
| Prospective test | paper observation with current data and abstention | forward validation outstanding |

Existing evidence: [cross-source footprint audit](research/2026-12-28-cross-source-footprint-broker-audit.md);
the session matrix and model checks are exposed through Optimisation and Model voting.

## Demo gate
The user requested demo trading as the next step. The execution cockpit now checks actual
reported demo account identity, freshness, broker/EA trade permission and diagnostic
persistence. These are necessary, not sufficient. Broker-backed durable risk ledger,
open orders/positions reconciliation, atomic reservation, exact lot and stop validation,
idempotent broker order lifecycle, protective exit/restart recovery, approved model and
verified quote/news inputs remain required. A live or contest account must never qualify.
There is no broker order-send route in this change. No order was placed, and no simulator
receipt should be represented as a broker fill.

## Verification
- Local Python suite: 460 tests passed (one unrelated pytest plugin deprecation).
- Production Next.js build: compiled, type-checked and generated successfully.
- Chromium and Playwright against the real Python loopback backend and built Next.js
  application: all 19 cockpits, exact submitted task receipts, historical-chart
  range and candle selection, footprint switching, missing data audit, keyboard/mobile
  navigation, demo-readiness block, backend outage and unsigned-update gates passed.
- Windows installer/desktop integration must pass CI on this new exact commit.
