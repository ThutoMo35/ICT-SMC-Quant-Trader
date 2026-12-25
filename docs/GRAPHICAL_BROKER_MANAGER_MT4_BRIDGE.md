# Graphical broker manager and MT4 bridge

## Run
On the Windows host where MetaTrader is installed:
```bash
python -m pip install -e ".[mt5]"
ict-smc-broker-manager
```
Open http://127.0.0.1:8765. The service refuses non-loopback binds. The MT5 password form posts only to the loopback service and the password is stored in the OS keychain. Never expose this port to a LAN or public network.

## MT5 demo pairing
The manager requests demo pairing only. The adapter verifies the account's reported trade mode is DEMO before accepting it. The adapter exposes account metadata only; it has no order submission or trade-modification method. The terminal may still report that algorithmic trading is enabled globally; this does not grant the manager a trade API. For safest testing, disable Algo Trading in the terminal and do not attach trade-capable EAs.

## MT4 demo bridge
Compile `mt4/ICTSMC_ReadOnlyBridge.mq4` in MetaEditor. In MT4, allow WebRequest to `http://127.0.0.1:8765`, attach the EA to a chart on a demo account, generate a pairing token in the local manager, and paste it into the EA input. It refuses a non-demo account and transmits account metadata only. It contains no OrderSend, OrderClose, OrderModify, or pending-order functions. Pairing token is stored in the OS keychain and displayed only at creation.

## Latency and lag
- Terminal ping: broker server ping reported by MetaTrader (displayed in milliseconds).
- MT4 bridge RTT: elapsed time for the previous EA-to-local-service WebRequest, returned on the next heartbeat.
- MT4 heartbeat age and jitter: local service receipt timing.
- MT5 heartbeat age: successful local account/terminal refresh; MT5 ping jitter compares consecutive terminal-reported ping samples.
Thresholds currently flag ping >=250 ms or bridge RTT >=500 ms as lagging, and ping >=500 ms or bridge RTT >=1000 ms as high latency. A heartbeat age above four expected intervals is stale. These are configurable operational heuristics, not guarantees about fills. Local bridge RTT is not broker network latency.

## Broker identification and research
Broker company and server are detected from terminal metadata and brand aliases are matched automatically. Company/server text alone is not proof of the contracting legal entity. The current UI marks legal entity, regulator, account types and current terms UNVERIFIED; an automated primary-source research provider is not yet wired into this local application. The next research integration must resolve jurisdiction, exact account agreement, regulator register, account schedule and current execution policy from primary sources, recording source URL, retrieval timestamp, effective date, section and confidence. Unknown/stale terms keep arbitrage blocked.

## Validation gates
- CI unit tests and static checks are necessary but not sufficient.
- MT4 EA must be compiled in MetaEditor; this repository CI does not compile MQL4.
- MT4/MT5 demo integration tests must be run on actual supported Windows terminal installations.
- Confirm login/server identity, account mode, metadata consistency, reconnect, disconnect, heartbeat loss, latency spikes and token rejection.
- Keep all order/trade APIs absent. This is not a live-trading release.
