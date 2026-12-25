# Graphical broker manager and MT4 bridge

## Run
On the Windows host where MetaTrader is installed:
```bash
python -m pip install -e ".[mt5]"
python -m ict_smc_quant.broker_manager
```
Open http://127.0.0.1:8765. The service refuses non-loopback binds. The password form posts only to the loopback service and the password is stored in the OS keychain. Never expose this port to a LAN or public network.

## MT5
The manager requests a demo connection only, reads account metadata, and refuses to proceed if terminal metadata reports trading allowed. This check must be verified on supported Windows/MT5 builds; a Python API connection is not proof of a disabled trading terminal. Do not enable automated trading or attach trade-capable EAs.

## MT4
Compile `mt4/ICTSMC_ReadOnlyBridge.mq4` in MetaEditor. In MT4, allow WebRequest to `http://127.0.0.1:8765`, attach the EA to a chart on a demo account, generate a pairing token in the local manager, and paste it into the EA input. It refuses a non-demo account and transmits account metadata only. It contains no OrderSend, OrderClose, OrderModify, or pending-order functions.

## Latency
- Terminal ping: broker server ping reported by MetaTrader.
- Heartbeat age and jitter: local service receipt timing.
- Bridge RTT: must be measured around the MT4 WebRequest and added to the heartbeat payload in a follow-up patch; this initial EA currently records the duration locally but does not transmit it.
These are distinct measurements. A stale heartbeat indicates bridge/network/disconnect trouble, not necessarily broker-side latency.

## Broker research
Company and server are detected from the terminal, but company string alone is not proof of the contracting legal entity. The research workflow must resolve jurisdiction, account agreement, entity/regulator register, account schedule and current execution policy from primary sources. Store each claim with source URL, retrieval timestamp, effective date and confidence. Unresolved identity or terms remains UNVERIFIED and arbitrage stays blocked.

## Validation gates
- Unit and CI tests are necessary but not sufficient.
- MT4/MT5 demo integration tests must be run on actual supported terminal installations.
- Confirm login/server identity, account mode, metadata consistency, reconnect, disconnect, heartbeat loss, latency spikes and token rejection.
- Keep all order/trade APIs absent. This is not a live-trading release.
