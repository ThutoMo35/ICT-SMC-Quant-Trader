# Development-agent connections and workflow

The agent source catalogue is `config/development_agent_sources.json`. Each
repository's README was retrieved from GitHub and its observed blob recorded.
These are **engineering references, not authenticated agent sessions**.
Not all local runtimes are installed, and free source code does not guarantee
free inference or market-data access.

## Workflow for the existing ICT-SMC defect and demo-commissioning work

1. **Plan:** use the existing repo map, exact issue, failing test and Git branch.
   Use the reviewed OpenCode read-only plan pattern and Jarvis cognitive-bus
   pattern rather than creating parallel orchestration in the trading core.
2. **Implement:** apply the Aider focused-repo-edit and mini-SWE isolated
   issue-reproduction patterns; keep a minimal patch, never import an
   unreviewed external trading engine.
3. **Independent checks:** refer to the Agents catalogue's event-sourcing,
   test-automation, risk, quantitative and security specialists. Use durable
   audit facts, idempotence and fail-closed order checks. Verify the patch against
   tests rather than accepting generated conclusions.
4. **Financial evidence:** use TradingAgents/ApexPredator's analyst, bullish and
   bearish reviewer, synthesis and risk roles. Only allow traceable, dated evidence;
   disallow external agents' ability to place orders. Their conclusions are inputs
   to the existing HCIDM, not substitutes for the protected strategy or hard risk
   governor.
5. **Local coordination:** when available, reuse the user's existing
   ULTRON JARVIS coding agent at its scoped local interface. OpenJarvis and the
   OpenUltron variants are candidate local assistants, not interchangeable services.
   OpenHands can coordinate separate engineering sessions; Continue can assist in
   VS Code. Do not enable duplicate frameworks by default.

## Verify runtime connectivity

On the intended machine, from the ICT-SMC repository root:

```powershell
python scripts/agent_readiness_probe.py
```

If the assistant is configured on a non-default local port, supply
`--assistant-port PORT`; Ollama defaults to 11434 and can use `--ollama-port`.
Jarvis and some OpenUltron builds both default to 8000; configure distinct ports
if running both and probe each. The report checks documented OpenAPI route
identity, local Ollama version endpoint and installed CLI names only. HTTPS,
authenticated or non-OpenAPI runtimes require separate verified configuration.
CLI presence does not mean a model or credentials are configured.

The cloud-host probe observed Codex installed; Jarvis, TradingAgents, OpenCode,
Aider, mini-SWE-agent, OpenHands, Continue CLI and Ollama were absent.
No documented local assistant or Ollama endpoint was reachable. The user's
Windows system was not connected. Do not claim an external agent was invoked or
access the user's local runtime until its actual computer is connected.

No auto-install, shell invocation of external code, external LLM request,
credential transfer, or trading command is performed by the probe. Once a
local service is available, validate its identity, specific read-only tooling,
permissions and model-cost configuration before a non-sensitive test task.
No live trading, order routing or risk-policy changes are delegated.

## Anthropic's official Claude Skills

The [official skills repository](https://github.com/anthropics/skills) is the
14th verified source. Eight reviewed skill files and their observed blob hashes
are recorded in the catalogue. Use their scoped methods where relevant:

- MCP builder: concise typed tools, bounded results, actionable errors, and permission boundaries.
- Web application testing: test the real rendered UI against the actual backend and collect receipts.
- Skill creator: evaluate prompts against measurable outcomes and compare baselines before adoption.
- Frontend design: preserve ICT-SMC Command Center identity and truthful upstream attribution while making controls functional and accessible.
- XLSX, PDF, DOCX, PPTX: reproducible reporting, formulas, source attribution and artifact validation.

These are static reference materials, not an installed Claude plugin or proof of
Claude runtime access. Inspect source and license before installing or executing
any scripts; use the existing trusted tooling where possible. No paid API or
broker-order permissions are granted by a skill.
