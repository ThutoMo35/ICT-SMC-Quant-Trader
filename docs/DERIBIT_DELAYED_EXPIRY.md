# Public Deribit options: scoped, delayed OI sensitivity

This increment connects public source evidence to the existing
`options_exposure.exposure_context` and thereby the existing advisory
`options_snapshot` runtime path, without a second trading engine or
strategy vote. The original strict supplied-chain `OptionSnapshot` format
and calculations are unchanged. The new `DelayedExpirySnapshot` has a
different status (`observed_delayed_oi_sensitivity`), not `observed_chain`.
Exact venue `DERIBIT_USDC_OPTIONS` and the dated forward symbol, e.g.
`BTC_USDC-4JAN27`, must match the consuming runtime. Do not substitute this
for BTCUSDT, BTC spot, XAUUSD, DXY, inverse options or other expiries.

## Provider and scope

Deribit documents public option ticker open interest as an underlying
base-coin amount, reported eight hours late, with no separate exact OI
measurement timestamp in that response. Per-instrument delta and gamma
are option price sensitivities; the ticker includes the expiry's forward
reference used for implied-volatility calculations. The linear BTC/ETH USDC
contract size is one base coin. The normalizer checks those exact fields and
rejects other contract types, currency, inconsistent listings, identity,
settling/expired books, missing/future/stale timestamps, malformed numbers,
provider errors, testnet, or incomplete capture. The nominal delayed time
range is explicitly an estimate; `oi_as_of` is null. Current Greeks and
delayed OI are **not** a synchronized current option chain or actual hedges.

Only a single complete selected expiry is supported, capped at 60 contracts.
Require provider inventory snapshots before and after every ticker source
message, equal exact economic instrument sets, provider-reported open state,
receipt times and hashes of raw bodies. Cached final source inventory older
than any ticker rejects the entire expiry. Raw data provenance is a local
capture, not an independent exchange attestation. Every row's own forward
price is used; neither index price nor contract size is multiplied into
base-coin OI a second time:

- Gross one-sided delta notional = sum of `abs(OI_base * delta * forward)`.
- Gross one-sided gamma sensitivity per 1% forward move = sum of
  `OI_base * gamma * forward^2 * 0.01`.

These are unsigned mechanical measures, not market-maker positioning,
market direction, trading P&L, or full-chain exposure. Signed inventory,
net dealer DEX/GEX, and trading authority remain absent.

## Reproduce the diagnostic from a source checkout

```powershell
& 'D:\ICT-SMC-Demo-Test\.venv\Scripts\python.exe' scripts\deribit_options_capture.py --base BTC --expiry 2027-01-04 --out D:\ICT-SMC-Options-Capture-20270104
& 'D:\ICT-SMC-Demo-Test\.venv\Scripts\python.exe' scripts\deribit_options_receipt_review.py D:\ICT-SMC-Options-Capture-20270104\manifest.json
```

Choose a future expiry listed on the venue. The first command uses public
HTTPS curl (requires curl), fixed endpoints, no curlrc, no credentials, no
redirects, no private or order API. At most 60 ticker calls paced at least
1.1 seconds between starts, plus two listing calls; fail closed on an error,
no automatic retry. A source capture may be complete but evidence review
blocked; the CLI returns nonzero for that distinction. For an already
captured expiry, review raw receipts offline, verify each digest/length and
reject path traversal/symlink and missing bracket. A separately captured
fresh `after-refresh.json` can be explicitly selected, but its actual source
time must cover every original ticker and remain within allowed receipt age.
The default curlrc-disabled transport is fixture-tested, not owner-PC
commissioned. Actual cloud captures below used the standard configured
public egress path and were validated using the final offline reader.

## Actual source check 2026-12-31

The [dated summary](research/2026-12-31-deribit-delayed-expiries.json) records
both selected expiry scopes, exact captured raw-body manifests and normalized
receipt digests (raw public source bodies archived outside Git). 95 public
HTTP 200 responses across the two bounded captures:

- **4 Jan 2027 BTC_USDC:** 34/34 ticker contracts, 17 strikes, 37 receipts
  including the fresh final inventory. The first inventory end did not
  bracket all provider events; one new observed inventory did, with exact
  matching scope. All 34 provider-reported delayed OI amounts were zero;
  gross delayed-OI sensitivity is therefore zero in this expiry only. This
  does not imply zero current interest or zero market-wide exposure.
- **1 Jan 2027 BTC_USDC:** 56/56 ticker responses and two inventory responses
  (nearest expiry chosen for a second source check, not based on strategy
  profitability). Three provider ticker response clocks exceeded the final
  inventory provider clock; attempts at a separate new end receipt failed
  (configured egress timeout). The complete expiry was rejected; no aggregate
  or guessed values published even though individual OI fields were nonzero.

No actual positions, trade, profit advantage, full multi-expiry chain,
current OI timestamp, venue-depth replenishment or dealer side verified.
Next verify fresh source bracket/stream with actual active OI; do not treat
these snapshots as the protected forward test or retune a strategy on them.

Sources: [ticker field units, delay and rate limit](https://docs.deribit.com/api-reference/market-data/public-ticker),
[linear USDC contract size](https://support.deribit.com/hc/en-us/articles/31424932728093-Linear-USDC-Options),
[options source collection](https://docs.deribit.com/articles/options-data-collection-best-practices).
