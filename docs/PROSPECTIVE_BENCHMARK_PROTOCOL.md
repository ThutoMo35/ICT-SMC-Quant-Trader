# Forward daily directional controls

Two frozen research-only controls are observed against new quotes after
issuance, independently of the protected ICT/SMC runtime. Use the existing
canonical SMA-seeded EMA 50/200 on the most recent 300 completed daily bars
and the sign of a 252-bar momentum return. One receipt per instrument/UTC
date, no overlapping control episodes while a prior outcome is unresolved.
Never trade them on the strength of this observation or use their unqualified
counterfactual returns as actual strategy PnL or learning labels.

Current supported exact source identities: TickerLayer FX EURUSD,
TickerLayer commodities XAUUSD, Binance futures USDM BTCUSDT. Each requires
300 ordered completed and recently received daily OHLC bars plus a valid
bid/ask quote aged no more than 15 seconds at receipt issuance. Reject
stale, missing or conflicting identity/timing. Data from one source is not
the actual MT5 broker feed. Immutable local JSON records bind issue time,
data hash, rules, prices, and receipt digest; not remote or cryptographic
attestation of provider truth. No credential or broker access.

A later quote of the same identity must be received in the 24–30 hour
window after issuance. Compare executable sides (long entry Ask and exit
Bid; short entry Bid and exit Ask). Additionally subtract 20 bps round-trip
friction stress and 1 bp adverse carry per elapsed day. This is a
quote-to-quote directional benchmark, **not an executable stop/TP or
portfolio simulation**. There is no fill, no sizing, no claim of measured
funding, commission, latency, or real performance. A missed window is
permanently marked missing; no backdated exit, no retuning. Neutral forecasts
have no scored return. Keep separately from the system's read-only
abstention and any qualified forward performance. At least 30 independent
outcomes and genuinely prospective evidence would be necessary for
further research; even then, quote controls alone never authorize trading.

Run with a provider snapshot JSON object keyed by exact symbol, each with
`history` (original provider response object) and `quote` object
containing `data` (original provider response) and `received_ms` (actual
local UTC epoch when fetched). TickerLayer response uses results and
timestamp; Binance uses result and time. Capture the quote after collecting
history. Run immediately, do not pass a caller-specified decision clock
in CLI. The state directory contains one immutable issue/outcome per
eligible observation; use a protected persistent private folder:

```
python -m ict_smc_quant.prospective_benchmark --input provider_snapshot.json --state-dir forward-benchmark
```

No automatic broker trade or promotion. Three genuine prospective
source-scoped issue receipts were recorded on 2026-12-29. Their first
outcomes are not yet due. Keep private source prices and receipt files
local.
