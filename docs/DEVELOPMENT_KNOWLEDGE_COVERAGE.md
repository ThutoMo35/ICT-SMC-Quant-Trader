# Development knowledge coverage

This supplements the existing 14 development-agent sources with 40 verified GitHub repositories spanning 10 engineering and trading-system disciplines. `config/development_knowledge_sources.json` stores the exact observed source-file Git blobs and acceptance criteria. Sources are references, not installed runtimes, proof of a profitable strategy, securities authorization or broker routing permission.

**Current OpenAI skills:** [openai/plugins](https://github.com/openai/plugins) is the official current Codex plugin example collection. [openai/skills](https://github.com/openai/skills) is now marked deprecated in its README, so prioritize the current repository. The reviewed Build Web Apps skill files include frontend app builder, frontend testing/debugging and React best practices. Apply only where relevant; do not redesign the existing APEX interface or introduce duplicate dependencies merely because a reference exists.

## OpenAI agent skills and MCP

- [openai/plugins](https://github.com/openai/plugins) — `README.md`
- [openai/skills](https://github.com/openai/skills) — `README.md`
- [openai/codex](https://github.com/openai/codex) — `README.md`
- [openai/openai-cookbook](https://github.com/openai/openai-cookbook) — `README.md`
- [openai/openai-agents-python](https://github.com/openai/openai-agents-python) — `README.md`
- [modelcontextprotocol/python-sdk](https://github.com/modelcontextprotocol/python-sdk) — `README.md`

**Acceptance:** Use current OpenAI plugin skills (openai/skills is deprecated); scoped tool permissions, typed outputs, agent traces, verified receipts, no duplicate orchestration.

## Broker execution and lifecycle

- [QuantConnect/Lean](https://github.com/QuantConnect/Lean) — `readme.md`
- [ccxt/ccxt](https://github.com/ccxt/ccxt) — `README.md`
- [EA31337/EA31337-classes](https://github.com/EA31337/EA31337-classes) — `README.md`
- [freqtrade/freqtrade](https://github.com/freqtrade/freqtrade) — `docs/lookahead-analysis.md`

**Acceptance:** Compare lifecycle and event-driven replay. MetaQuotes official docs override examples. Verify exact demo mode, stable idempotency, persistent risk reservations, orders/positions/deals reconciliation and protective exit recovery.

## Quantitative strategy and risk validation

- [kernc/backtesting.py](https://github.com/kernc/backtesting.py) — `README.md`
- [ranaroussi/quantstats](https://github.com/ranaroussi/quantstats) — `README.md`
- [freqtrade/freqtrade](https://github.com/freqtrade/freqtrade) — `docs/lookahead-analysis.md`
- [scipy/scipy](https://github.com/scipy/scipy) — `README.rst`

**Acceptance:** Cost-aligned independent replay; causal features, out-of-sample results, expectancy, R, risk-adjusted metrics, conservative sizing and drawdown. No synthetic or in-sample profitability claims.

## ML and learning integrity

- [microsoft/qlib](https://github.com/microsoft/qlib) — `docs/component/data.rst`
- [scikit-learn/scikit-learn](https://github.com/scikit-learn/scikit-learn) — `doc/modules/cross_validation.rst`
- [pytorch/pytorch](https://github.com/pytorch/pytorch) — `README.md`

**Acceptance:** Chronological splits, purging overlapping labels where needed, untouched holdout, calibration against baseline and conservative promotion. No automated live self-promotion.

## Market data, macro, time and provenance

- [Leo4815162342/dukascopy-node](https://github.com/Leo4815162342/dukascopy-node) — `README.md`
- [mortada/fredapi](https://github.com/mortada/fredapi) — `README.md`
- [eggert/tz](https://github.com/eggert/tz) — `README`
- [unionai-oss/pandera](https://github.com/unionai-oss/pandera) — `README.md`
- [apache/arrow](https://github.com/apache/arrow) — `README.md`
- [pandas-dev/pandas](https://github.com/pandas-dev/pandas) — `README.md`
- [pola-rs/polars](https://github.com/pola-rs/polars) — `README.md`
- [duckdb/duckdb](https://github.com/duckdb/duckdb) — `README.md`

**Acceptance:** Exact instruments and venues, UTC/DST, revisions and receipt timing, malformed bars, missingness, spreads and source independence. Use existing storage and feature engine; no replacement without measured evidence.

## Persistence, backend and API

- [sqlite/sqlite](https://github.com/sqlite/sqlite) — `README.md`
- [fastapi/fastapi](https://github.com/fastapi/fastapi) — `README.md`
- [pydantic/pydantic](https://github.com/pydantic/pydantic) — `README.md`

**Acceptance:** Durable SQLite transactions and restore/recovery tests, strict typed contract, fail-closed validation, secrets not exposed, no duplicate backend.

## Security and supply chain

- [OWASP/ASVS](https://github.com/OWASP/ASVS) — `README.md`
- [OWASP/wstg](https://github.com/OWASP/wstg) — `README.md`
- [semgrep/semgrep](https://github.com/semgrep/semgrep) — `README.md`
- [pypa/pip-audit](https://github.com/pypa/pip-audit) — `README.md`
- [ossf/scorecard](https://github.com/ossf/scorecard) — `README.md`

**Acceptance:** Authorized local testing only, verify origin/session and data validation, secrets, dependency audit and least privilege. Preserve optional-media quarantine.

## UI and browser QA

- [microsoft/playwright](https://github.com/microsoft/playwright) — `README.md`
- [openai/plugins](https://github.com/openai/plugins) — `README.md`

**Acceptance:** Actual rendered browser controls and backend receipts, keyboard/mobile, missing/stale data, error cases, and React performance. Preserve design identity.

## Automated tests and Windows install

- [pytest-dev/pytest](https://github.com/pytest-dev/pytest) — `README.rst`
- [HypothesisWorks/hypothesis](https://github.com/HypothesisWorks/hypothesis) — `README.md`
- [astral-sh/uv](https://github.com/astral-sh/uv) — `README.md`
- [actions/setup-python](https://github.com/actions/setup-python) — `README.md`
- [actions/setup-node](https://github.com/actions/setup-node) — `README.md`
- [microsoft/winget-cli](https://github.com/microsoft/winget-cli) — `README.md`

**Acceptance:** Boundary and fault-injection tests; clean venv and lock, pinned runner tools, actual desktop/browser regression, exact head CI, signed release.

## Operational monitoring and incident audit

- [prometheus/prometheus](https://github.com/prometheus/prometheus) — `README.md`
- [sqlite/sqlite](https://github.com/sqlite/sqlite) — `README.md`

**Acceptance:** Observe true heartbeat, lag, risk rejections, discrepancies, order state and failure reason; persistent audit receipts. No new monitoring service unless needed.

## Primary MT5 contract references

- [MetaQuotes MT5 Python integration](https://www.mql5.com/en/docs/python_metatrader5)
- [Account modes](https://www.mql5.com/en/docs/constants/environment_state/accountinformation)
- [Order check](https://www.mql5.com/en/docs/python_metatrader5/mt5ordercheck_py)
- [Order send](https://www.mql5.com/en/docs/python_metatrader5/mt5ordersend_py)
- [Positions](https://www.mql5.com/en/docs/python_metatrader5/mt5positionsget_py)
- [Active orders](https://www.mql5.com/en/docs/python_metatrader5/mt5ordersget_py)
- [Deal history](https://www.mql5.com/en/docs/python_metatrader5/mt5historydealsget_py)

## Development priorities

1. Demo-only durable risk and execution lifecycle, then terminal-specific read-only checks and gated commissioning.
2. Improve market-data evidence quality and cost-aware risk-adjusted out-of-sample validation before promoting any strategy/model.
3. Finish required security, install and real UI integration defects. Keep the quarantined optional-media package unavailable until its audit is clean.
4. Continue incremental tests, exact-head CI and evidence-based task completion. Existing baseline, no martingale and live-order lock are permanent constraints unless appropriately authorized (no martingale never changes).

Do not auto-install any external stack or make a duplicate trading engine. Read relevant source files and official documentation before changing a subsystem; use source methods as reviewed design knowledge. Only connected tools and actually verified runtimes count as execution.
