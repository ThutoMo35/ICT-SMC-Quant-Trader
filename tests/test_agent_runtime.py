from ict_smc_quant.agent_runtime import (
    AgentPolicy, EvaluationCase, ToolRequest, ToolSpec,
    evaluate_agent, run_agent,
)


def test_read_only_tool_observation_is_added_to_next_planner_context():
    seen = []
    def planner(context):
        seen.append(context)
        if not context.observations:
            return ToolRequest("prices", {"symbol": "BTCUSDT"})
        return None

    tool = ToolSpec("prices", lambda args: {"price": 100.0})
    result = run_agent(
        supplied_data={"venue": "paper"},
        planner=planner,
        tools=[tool],
        policy=AgentPolicy(frozenset({"prices"})),
    )
    assert result.status == "completed"
    assert result.steps == 1
    assert result.observations[0].result == {"price": 100.0}
    assert seen[1].observations[0].status == "success"


def test_unknown_or_unallowlisted_tool_is_blocked_without_invocation():
    calls = []
    result = run_agent(
        supplied_data={},
        planner=lambda _: ToolRequest("place_order", {}),
        tools=[ToolSpec("place_order", lambda args: calls.append(args), read_only=False)],
        policy=AgentPolicy(frozenset({"prices"})),
    )
    assert result.status == "blocked"
    assert calls == []


def test_non_read_only_tool_is_blocked_even_when_allowlisted():
    calls = []
    result = run_agent(
        supplied_data={},
        planner=lambda _: ToolRequest("mutate", {}),
        tools=[ToolSpec("mutate", lambda args: calls.append(args), read_only=False)],
        policy=AgentPolicy(frozenset({"mutate"})),
    )
    assert result.status == "blocked"
    assert calls == []


def test_only_read_only_idempotent_tools_are_retried():
    attempts = []
    def flaky(_):
        attempts.append(1)
        if len(attempts) == 1:
            raise TimeoutError("temporary")
        return "fresh"

    result = run_agent(
        supplied_data={},
        planner=lambda ctx: None if ctx.observations else ToolRequest("quote", {}),
        tools=[ToolSpec("quote", flaky, read_only=True, idempotent=True)],
        policy=AgentPolicy(frozenset({"quote"}), max_retries=1),
    )
    assert result.status == "completed"
    assert len(attempts) == 2
    assert [o.status for o in result.observations] == ["error", "success"]
    assert result.observations[-1].result == "fresh"


def test_non_idempotent_read_tool_is_not_retried():
    attempts = []
    def flaky(_):
        attempts.append(1)
        raise TimeoutError("uncertain response")

    result = run_agent(
        supplied_data={},
        planner=lambda _: ToolRequest("lookup", {}),
        tools=[ToolSpec("lookup", flaky, read_only=True, idempotent=False)],
        policy=AgentPolicy(frozenset({"lookup"}), max_retries=4),
    )
    assert result.status == "tool_error"
    assert len(attempts) == 1


def test_failed_tool_result_is_not_silently_accepted_as_evidence():
    result = run_agent(
        supplied_data={},
        planner=lambda _: ToolRequest("prices", {}),
        tools=[ToolSpec("prices", lambda _: (_ for _ in ()).throw(ValueError("bad payload")))],
        policy=AgentPolicy(frozenset({"prices"}), max_retries=0),
    )
    assert result.status == "tool_error"
    assert result.observations[0].result is None
    assert "no result was treated as evidence" in result.reason


def test_step_limit_stops_unbounded_planner():
    result = run_agent(
        supplied_data={},
        planner=lambda _: ToolRequest("prices", {}),
        tools=[ToolSpec("prices", lambda _: 1)],
        policy=AgentPolicy(frozenset({"prices"}), max_steps=2),
    )
    assert result.status == "step_limit"
    assert result.steps == 2


def test_evaluation_suite_reports_expected_statuses():
    cases = [
        EvaluationCase("normal", {}, "completed"),
        EvaluationCase("blocked", {}, "blocked"),
    ]
    def planner(context):
        if context.supplied_data.get("block"):
            return ToolRequest("unknown", {})
        return None

    cases[1] = EvaluationCase("blocked", {"block": True}, "blocked")
    report = evaluate_agent(
        cases=cases, planner=planner, tools=[],
        policy=AgentPolicy(frozenset()),
    )
    assert report.total == 2
    assert report.passed == 2
    assert report.pass_rate == 1.0
