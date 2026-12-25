# ICT-SMC Quant Trader

Research-first ICT/SMC market scanning and forecasting primitives, with
read-only MetaTrader broker handshake foundations.

## Current modules
- Immutable market, forecast and setup contracts.
- Naive random-walk and historical-mean forecast baselines.
- Deterministic ICT/SMC scanner: IRL/ERL sweeps, FVG, BOS and CISD proxy.
- Candle Range Theory (CRT) and Opening Range Breakout (ORB) setup scanners.
- Broker-name matching, terminal discovery, MT5 read-only adapter and MT4 demo telemetry bridge scaffold.
- Controlled self-reengineering pipeline: immutable baseline, isolated challenger candidates, walk-forward/stress gates, human approval, audit trail and rollback.

## Broker connection security
Never paste broker passwords into ChatGPT, GitHub or source code. The planned
application uses an OS keychain/encrypted vault and stores only a credential
reference. Select the exact server shown in the terminal. Broker-brand matching
does not guess server names. Current code does not submit or modify orders.

For MT5 on the Windows machine running the terminal, install the optional
dependency with: python -m pip install -e ".[mt5]". Then install the package
and run the interactive pairing prompt with: python -m pip install -e . and
ict-smc-broker connect. Password entry is hidden and saved in the OS keychain.
Do not put passwords in command-line arguments.

The CLI accepts typed broker names, shows matching brand suggestions, and
requires the exact server name from the terminal. It does not invent server
names. MT4 requires a separately developed and security-reviewed local
read-only EA bridge; the current adapter intentionally fails closed.

## Tests
Run python -m pip install -e ., then python -m compileall -q src tests,
python -m unittest discover -s tests -v and python -m pip check.

All scanner outputs are research candidates. Evidence scores are not calibrated
win probabilities. No demo or live trading is enabled by these modules.


## Graphical local broker manager (demo/read-only)
On the Windows machine with MetaTrader installed:

```bash
python -m pip install -e ".[mt5]"
ict-smc-broker-manager
```

Open `http://127.0.0.1:8765`. MT5 demo pairing and the MT4 read-only demo EA bridge are supported as an integration scaffold. The MT4 EA source is in `mt4/ICTSMC_ReadOnlyBridge.mq4`; compile it in MetaEditor, allow WebRequest to the loopback manager URL, generate a pairing token in the UI and paste it into the EA inputs. Never expose the manager port outside loopback.

The manager has no trade placement/modification/close endpoints. CI tests do not replace terminal-specific demo integration tests. Broker company/server detection is automatic from terminal metadata, but legal entity, regulator and current terms remain unverified until primary documents and the exact account jurisdiction are researched. See `docs/GRAPHICAL_BROKER_MANAGER_MT4_BRIDGE.md`.


## Controlled self-reengineering
The system can evaluate isolated challenger configurations through an evidence-gated improvement lifecycle. It cannot rewrite its own source code, replace the protected ICT/SMC baseline, alter risk settings or enable trading. Candidate promotion requires out-of-sample evidence, chronological walk-forward validation, realistic costs, robustness/risk checks and explicit human approval.

See [docs/SELF_REENGINEERING.md](docs/SELF_REENGINEERING.md) for the complete lifecycle, metrics, gates and rollback process. The first implementation is available as `SelfReengineeringPipeline` in `ict_smc_quant.self_improvement`.


## Broker and operational telemetry
The broker manager persists demo-account snapshots, heartbeat/latency events and MT5 closing-deal observations into a local SQLite WAL database. MT5 deal ingestion is idempotent; incomplete cost coverage and unknown strategy attribution are explicitly flagged. MT4 heartbeat telemetry is persisted, while MT4 closed-trade history awaits broker-timezone normalization. See [docs/TELEMETRY_INTEGRATION.md](docs/TELEMETRY_INTEGRATION.md).

Set `ICTSMC_TELEMETRY_DB` to override the default local database path. View persisted counts at `http://127.0.0.1:8765/api/telemetry/summary`. Account-scoped performance is available from `/api/telemetry/performance?account_id=...&starting_equity=...`. Metrics never combine accounts or currencies. No telemetry is uploaded to a cloud service.

The self-reengineering controller exposes `observe_telemetry(...)` to capture persisted account-/strategy-scoped outcomes and flag measured deterioration or data-quality gaps for investigation. These observations do not bypass walk-forward, stress-test or human-approval gates.
