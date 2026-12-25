"""Bounded, read-only agent orchestration for research and risk analysis.

This module deliberately has no LLM, broker, network, filesystem, or order API.
A future planner may be model-backed, but every proposed tool call is checked
against an explicit allowlist and read-only policy before execution.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Mapping, Sequence


@dataclass(frozen=True, slots=True)
class ToolRequest:
    name: str
    arguments: Mapping[str, object]


@dataclass(frozen=True, slots=True)
class ToolSpec:
    name: str
    invoke: Callable[[Mapping[str, object]], object]
    read_only: bool = True
    idempotent: bool = True

    def __post_init__(self) -> None:
        if not self.name.strip():
            raise ValueError("tool name is required")


@dataclass(frozen=True, slots=True)
class AgentPolicy:
    allowed_tools: frozenset[str]
    max_steps: int = 8
    max_retries: int = 1
    require_read_only: bool = True

    def __post_init__(self) -> None:
        if self.max_steps < 1 or self.max_retries < 0:
            raise ValueError("max_steps must be positive and max_retries non-negative")


@dataclass(frozen=True, slots=True)
class AgentObservation:
    tool_name: str
    status: str
    attempt: int
    result: object | None = None
    error: str | None = None


@dataclass(frozen=True, slots=True)
class AgentContext:
    supplied_data: Mapping[str, object]
    observations: tuple[AgentObservation, ...]


@dataclass(frozen=True, slots=True)
class AgentRun:
    status: str
    steps: int
    observations: tuple[AgentObservation, ...]
    reason: str


Planner = Callable[[AgentContext], ToolRequest | None]


def run_agent(
    *,
    supplied_data: Mapping[str, object],
    planner: Planner,
    tools: Sequence[ToolSpec],
    policy: AgentPolicy,
) -> AgentRun:
    """Run a bounded tool-observation loop; policy violations fail closed.

    Retries are permitted only for tools explicitly marked both read-only and
    idempotent. Tool exceptions are recorded as observations, never converted
    into market facts. The planner receives only supplied data and observations.
    """
    registry: dict[str, ToolSpec] = {}
    for tool in tools:
        if tool.name in registry:
            raise ValueError(f"duplicate tool name: {tool.name}")
        registry[tool.name] = tool

    observations: list[AgentObservation] = []
    for step in range(1, policy.max_steps + 1):
        context = AgentContext(dict(supplied_data), tuple(observations))
        try:
            request = planner(context)
        except Exception as exc:
            return AgentRun("planner_error", step - 1, tuple(observations),
                            f"Planner failed: {type(exc).__name__}: {exc}")
        if request is None:
            return AgentRun("completed", step - 1, tuple(observations),
                            "Planner completed without requesting another tool.")

        if request.name not in policy.allowed_tools:
            return AgentRun("blocked", step - 1, tuple(observations),
                            f"Tool '{request.name}' is not allowlisted.")
        tool = registry.get(request.name)
        if tool is None:
            return AgentRun("blocked", step - 1, tuple(observations),
                            f"Allowlisted tool '{request.name}' is not registered.")
        if policy.require_read_only and not tool.read_only:
            return AgentRun("blocked", step - 1, tuple(observations),
                            f"Tool '{request.name}' is not read-only.")

        retry_limit = policy.max_retries if tool.read_only and tool.idempotent else 0
        succeeded = False
        for attempt in range(1, retry_limit + 2):
            try:
                result = tool.invoke(dict(request.arguments))
                observations.append(AgentObservation(
                    request.name, "success", attempt, result=result
                ))
                succeeded = True
                break
            except Exception as exc:
                observations.append(AgentObservation(
                    request.name, "error", attempt,
                    error=f"{type(exc).__name__}: {exc}",
                ))
        if not succeeded:
            return AgentRun("tool_error", step, tuple(observations),
                            f"Tool '{request.name}' failed; no result was treated as evidence.")

    return AgentRun("step_limit", policy.max_steps, tuple(observations),
                    "Maximum agent steps reached; no further tool calls were made.")


@dataclass(frozen=True, slots=True)
class EvaluationCase:
    name: str
    supplied_data: Mapping[str, object]
    expected_status: str


@dataclass(frozen=True, slots=True)
class EvaluationResult:
    total: int
    passed: int
    failed_cases: tuple[str, ...]

    @property
    def pass_rate(self) -> float:
        return self.passed / self.total if self.total else 0.0


def evaluate_agent(
    *,
    cases: Sequence[EvaluationCase],
    planner: Planner,
    tools: Sequence[ToolSpec],
    policy: AgentPolicy,
) -> EvaluationResult:
    """Run deterministic acceptance cases; this is not a trading-performance test."""
    failed: list[str] = []
    for case in cases:
        result = run_agent(
            supplied_data=case.supplied_data,
            planner=planner,
            tools=tools,
            policy=policy,
        )
        if result.status != case.expected_status:
            failed.append(case.name)
    return EvaluationResult(len(cases), len(cases) - len(failed), tuple(failed))
