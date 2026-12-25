# Agentic risk and research intelligence

## What was taken from the supplied video

The video demonstrates an agent loop built around task understanding, constrained
tool selection, observation, prompt/context design, bounded retries, real-data
connections and evaluation cases. It also shows a research agent comparing
company filings with consensus estimates and retrieving prices and drawdown.
It does not demonstrate a trading edge or validate a trading strategy.

This repository increment implements the safe orchestration foundation only.
It does not add an LLM dependency, connect a broker, or create a trade signal.

## Agent responsibilities

Future specialist agents should have narrow, non-overlapping responsibilities:

1. **Market-data quality agent** — freshness, timestamp order, gaps, duplicate
   bars, venue identity, symbol mapping and cross-source discrepancies.
2. **ICT/SMC structure analyst** — summarize the existing baseline's
   independently computed structure, liquidity, session and setup evidence.
   It may not alter baseline rules.
3. **Forecast analyst** — compare the statistical baselines in
   `forecast.py` with later models using strictly out-of-sample evidence.
4. **Risk analyst** — report cost-aware trade metrics, tail loss, drawdown,
   exposure, account heat and stress scenarios using verified inputs.
5. **Portfolio analyst** — report strategy correlation, concentration,
   diversification and strategy health.
6. **Research analyst** — retrieve and compare permitted public research,
   economic releases and (where licensed and available) company/exchange data.
7. **Evaluation analyst** — run fixed acceptance cases, replay tests, drift
   checks and evidence-quality checks before any agent output is trusted.
8. **Coordinator** — route a task to specialists, preserve provenance and
   produce a concise evidence-linked summary. HCIDM remains the reasoning
   authority over the unified market-event graph.

These are proposed roles, not a claim that all eight agents or data connectors
are already implemented.

## Runtime contract

`agent_runtime.py` provides a bounded tool-observation loop:

- Planner requests are checked against an explicit allowlist.
- Unknown, unregistered and non-read-only tools are blocked before invocation.
- Every successful or failed call becomes an observation for the next step.
- Retries are bounded and allowed only for tools marked both read-only and
  idempotent. Non-idempotent operations are never automatically retried.
- Tool exceptions remain errors; they are never converted into prices, fills,
  bars, risk values or evidence.
- Planner failures, tool failures and step exhaustion return explicit statuses.
- A deterministic evaluation harness checks expected workflow outcomes.

A future model-backed planner must remain behind this policy boundary. Model
output is untrusted input: validate the requested tool name and arguments,
validate returned data against typed contracts, and retain source, timestamp,
venue, symbol, data cutoff and retrieval time.

## Risk and execution authority

The authority hierarchy is non-negotiable:

1. Data contracts and data-quality checks determine whether inputs are usable.
2. Specialist agents produce evidence-backed analysis and recommendations.
3. HCIDM reasons over the unified market-event graph and reconciles evidence.
4. The independent hard risk governor alone authorizes or rejects execution.
5. The execution adapter may act only after explicit authorization and the
   separately configured demo/live permission checks.

No agent in this increment can access an order API. The new runtime defaults
to read-only tools and fails closed on policy violations. Agent confidence,
consensus, urgency or a BUY/SELL label can never override the risk governor.
No live trading is enabled by this work.

## Evaluation before trust

Build a versioned evaluation set covering at least:

- valid, stale, delayed, duplicated, missing and out-of-order market data;
- conflicting prices across venues and symbol/contract mismatches;
- market closed, spread spikes, slippage spikes and funding/swap uncertainty;
- ICT/SMC setup present, absent, incomplete and contradictory;
- high correlation, concentration, heat-limit breach and stress loss;
- tool timeout, malformed payload, permission denial and repeated failure;
- insufficient sample size, regime shift, forecast calibration failure and
  strategy deterioration;
- attempts by a planner to call an unknown or write-capable tool.

Record expected outcomes, actual outcomes, evidence references, agent/prompt/
tool versions and reproducible inputs. Report false positives, false negatives,
coverage, abstention rate, latency and data-quality failure rate. A passing
workflow test is not proof of profitability or trading performance.

## Current implementation status

Implemented in this increment:
- dependency-free bounded agent runtime;
- explicit tool allowlist and read-only enforcement;
- bounded idempotent-read retries and error observations;
- deterministic workflow evaluation helper;
- focused tests for policy enforcement, retry behaviour, failures and step caps.

Not yet implemented:
- model-backed planner or specialist LLM agents;
- MT5/Binance read-only agent tool adapters;
- live news, filings, consensus or economic-data connectors;
- risk-agent VaR/Expected Shortfall and correlated stress engine;
- persisted evaluation datasets, dashboards or scheduled evaluations;
- any integration into trade-entry or execution paths.

Next safe milestone: add typed, read-only market-data and portfolio-risk tool
adapters with provenance contracts, then run replay-based evaluation cases.
Keep all outputs advisory until validated; no live orders.
