# Native adaptive check-only background service

Repeated manual chart-script launch and challenge entry caused missing or stale
responses on the owner Windows terminal. The native service removes that
manual step after a one-time start. It reuses the exact adaptive diagnostic
source and risk limits, with up to three refreshes of a changed preflight
**before any broker check call** only. It never retries a called check, sends
an order or alters an existing position. The expected account is bound in a
local scope file. Every request still verifies exact demo identity; switching
to another account pauses readiness. No passwords, API keys, internet listener,
broker order placement or automatic periodic trading.

The service uses a single-instance file lock, local readiness heartbeat and
one explicitly prepared queue entry with unique challenge. A local CLI waits
up to 45 seconds and validates/consumes the fresh JSON result automatically.
New requests cannot silently replace an unconsumed/pending request. An
interrupted attempt is not considered authorization or a successful check.
Files are local, unattested, and not protective against a malicious same-user
process. This is diagnostic commissioning only; no broker risk eligibility,
official baseline, trained strategy or prospective performance claim.

## Windows workflow

Upgrade the installed package to the pinned revision for version 0.2.5,
then stage the service:

```powershell
& $python -m ict_smc_quant.broker_cli native-service-install --mt5-data-dir $data
```

Enter exact demo server and login once. Compile the returned
ICTSMC_NativeAdaptiveService.mq5 under MQL5/Services in MetaEditor; zero errors
is required. In MT5 Navigator, refresh **Services**, use Add Service (or
double-click the compiled service), then start its instance. No challenge
input or chart attachment is needed.

```powershell
& $python -m ict_smc_quant.broker_cli native-service-status
& $python -m ict_smc_quant.broker_cli native-service-run --symbol XAUUSD --side buy
```

When the first command reports service_ready, the second prepares a single
hypothetical check request and waits for the service response. The side
is commissioning geometry only; min/AutoLot risk logic remains independent.
If check is unavailable, blocked, invalidated, rejected, or times out, inspect
its native service Journal; do not disable protections or blindly repeat a
broker call. Stop the service from Navigator when finished. A previously
unconsumed reply may be verified through native-check-verify; do not reuse
an expired receipt, and do not remove the pending/attempt data simply to
bypass a check. Native service compilation/runtime require owner Windows
evidence; hosted tests exercise generation, scope binding and file roundtrip.

Reference: [MQL5 OnStart](https://www.mql5.com/en/docs/event_handlers/onstart)
and [MQL5 Programming for Traders, scripts and services](https://www.mql5.com/files/book/mql5book.pdf#page=632).
