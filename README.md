# ICT-SMC Quant Trader

Research-first ICT/SMC market scanning and forecasting primitives, with
read-only MetaTrader broker handshake foundations.

## Current modules
- Immutable market, forecast and setup contracts.
- Naive random-walk and historical-mean forecast baselines.
- Deterministic ICT/SMC scanner: IRL/ERL sweeps, FVG, BOS and CISD proxy.
- Candle Range Theory (CRT) and Opening Range Breakout (ORB) setup scanners.
- Broker-name matching, terminal discovery and MT5 read-only handshake adapter.
  MT4 remains unavailable until its local EA bridge exists.

## Broker connection security
Never paste broker passwords into ChatGPT, GitHub or source code. The planned
application uses an OS keychain/encrypted vault and stores only a credential
reference. Select the exact server shown in the terminal. Broker-brand matching
does not guess server names. Current code does not submit or modify orders.

For MT5 on the Windows machine running the terminal, install the optional
dependency with: python -m pip install -e ".[mt5]"

MT4 requires a separately developed and security-reviewed local read-only EA
bridge; the current adapter intentionally fails closed.

## Tests
Run python -m pip install -e ., then python -m compileall -q src tests,
python -m unittest discover -s tests -v and python -m pip check.

All scanner outputs are research candidates. Evidence scores are not calibrated
win probabilities. No demo or live trading is enabled by these modules.
