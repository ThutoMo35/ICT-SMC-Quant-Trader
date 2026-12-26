# LangChain, LangGraph and MT5 MCP integration

## Purpose
LangChain provides model/tool integration; LangGraph provides explicit stateful workflow orchestration. They are optional additions, not replacements for deterministic scanner, point-in-time validation, or the independent hard risk governor.

Install on Python 3.11+:
```bash
python -m pip install -e ".[orchestration]"
```
The extra uses `langchain[mcp]` and `langgraph`. The legacy `langchain-mcp-adapters` package is intentionally not used; current LangChain Python documentation places MCP support in `langchain.mcp`.

## MT5 MCP connection
The repository already has an official MetaTrader5 Python read-only handshake adapter. `ict_smc_quant.mt5_mcp.mt5_read_only_tools` adds an MCP client boundary.

Configure on the machine running the terminal:
- `ICT_SMC_MT5_MCP_URL`: actual MCP Streamable HTTP endpoint exposed by the installed MT5 terminal/server.
- `ICT_SMC_MT5_MCP_READ_ONLY_TOOLS`: comma-separated exact read-only tool names discovered from that server and approved by the operator.

The connector fails closed if URL or allowlist is absent, if an allowlisted tool is missing, or if a tool name indicates state-changing order/trade operations. The endpoint must also enforce read-only server-side permissions. Tool names are never guessed and all discovered tools are never exposed to an LLM.

**Connection status:** integration code is prepared, but a live connection is not yet established. The local MT5 MCP server must be installed/running and its endpoint plus exact read-only tool names must be configured and verified. MT5 MCP servers can expose order placement and management; these must remain inaccessible.

## LangGraph
`ict_smc_quant.research_graph.build_research_graph()` compiles a deterministic input-validation graph. It rejects inputs without a dataset hash, point-in-time validation, complete historical spread data and passed leakage checks. It does not call an LLM, broker, account or order endpoint.

Future graph nodes may orchestrate dataset creation, training, calibration, evaluation and drift reports. LLM nodes remain advisory. The independent hard risk governor remains the sole execution authorization authority.

## Data-source policy
See `config/data_sources_manifest.json`. Priority:
1. Target broker MT5 tick/bar history for execution parity.
2. Dukascopy historical Bid/Ask ticks for broader coverage and cross-checking.
3. FRED/ALFRED vintage-aware macroeconomic observations.
4. Structured economic-calendar API where terms permit historical use.

FRED observation dates are not publication timestamps. Reconstruct vintages with real-time fields and source release calendars. BI5 decoding requires instrument-specific price scaling and raw-record validation. Never silently replace missing Bid/Ask history with synthetic midpoint data for execution validation.

## Safety
- Read-only MT5 data access only.
- No order placement, modification, cancellation or position-closing tools.
- No credentials in source, logs, prompts, manifests or Git.
- No live trading activation.
- LangChain/LangGraph cannot alter strategy baselines or risk limits.
- Model outputs remain research/shadow recommendations until separately validated and explicitly approved.
