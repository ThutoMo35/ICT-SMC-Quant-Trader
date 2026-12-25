# Broker connections, CRT and ORB

## Connection model
The local CLI workflow is: run ict-smc-broker connect; choose MT4 or MT5; type
a broker brand or review the brand matches; enter the exact server shown by the
terminal (demo/live labels matter); enter the account login; provide the
password through hidden terminal input; save it under a non-secret credential
reference in the OS keychain; run a read-only handshake;
verify returned login, company, server and account currency; then show connection
health and freshness.

Broker-name lookup is a brand hint only. It must never infer a server or silently
select a live server. A broker can have multiple regulated entities, server
clusters and demo/live endpoints. The terminal's own server selector is
authoritative. Unknown brokers remain supported through free-text broker and
server values.

## Credential security
- Do not ask users to paste broker passwords into ChatGPT, GitHub issues, logs,
  source files, committed environment files or analytics.
- Store secrets only in an OS keychain or dedicated encrypted vault. The
  application stores a non-secret credential reference. OSKeyringSecretProvider
  supports explicit store/get/delete operations and refuses a null or fail
  backend rather than silently using a plaintext fallback.
- Read-only access is the default. No withdrawal permissions.
- Never log passwords, tokens, full account identifiers or raw secret-provider
  responses. Mask account identifiers in UI and audit events.
- Require explicit user confirmation for each account pairing.
- Clearly distinguish demo and live account environments.
- A successful handshake checks identity/connectivity; it does not authorize
  orders. This implementation contains no order submission API.

## MT5
The official MetaTrader5 Python package is optional and supported on the
Windows host running the MT5 terminal. Install with pip install .[mt5] on that
host. The broker extra (pip install .[broker]) provides OS keychain support. The current adapter initializes the terminal and reads account metadata.
Production integration still needs a supervised local service, OS keychain
implementation, heartbeat, reconnect/backoff, account-change detection and
contract tests against broker demo terminals.

## MT4
MT4 does not provide the same supported Python package. A paired local MQL4 EA
bridge is required. The adapter currently fails closed and reports the bridge
as unavailable; it does not claim an MT4 connection. The bridge must be
localhost-only, authenticated, versioned, read-only and separately reviewed
before it can be enabled.

## CRT strategy
CRT means Candle Range Theory in this project. The initial deterministic rule
uses a reference candle range. A later candle raids one side and closes back
inside; the opposite side of the reference range is recorded as a theoretical
draw. This is a research candidate, not a guaranteed target or automatic entry.
Reference candle selection, timeframe, expiry and confirmation need historical
validation.

## ORB strategy
Opening Range Breakout uses the first N closed bars after a configurable local
session start and IANA timezone. A candidate is emitted only after a close
outside the range. Daylight-saving offsets are handled through zoneinfo, but
holidays, early closes, exchange-specific calendars and broker session times
must be configured explicitly.

## Current status and gates
Implemented in this branch:
- Broker brand alias matching and free-text broker/server contracts.
- MT5 terminal discovery and read-only account handshake adapter.
- MT4 adapter contract that safely reports unavailable until the local bridge
  exists.
- CRT and ORB deterministic setup candidate modules.
- Unit tests and CI checks.

Not yet implemented:
- Graphical app credential-entry UI; the current local CLI prompts securely and
  uses the OS keychain.
- Signed MT4 bridge and MT4 terminal discovery.
- Background terminal service, heartbeat/reconnect and multi-account lifecycle.
- Live market data streaming, shared database attribution and risk governor.
- Any trading or order-routing operation.

Never enter real broker credentials into this repository or chat.


## Validation record
The branch CI is configured to compile the package, run all unit tests and
check dependency consistency. Synthetic CRT/ORB and broker-contract tests do
not validate a real broker connection or strategy profitability. A real MT5
handshake must be tested on the user's supported Windows host against a demo
server. MT4 remains blocked until its bridge is implemented and reviewed.
