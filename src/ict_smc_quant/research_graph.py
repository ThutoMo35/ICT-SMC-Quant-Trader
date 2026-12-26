"""Deterministic LangGraph validation shell; no autonomous trading agent."""
from __future__ import annotations
from typing import TypedDict

class ResearchState(TypedDict, total=False):
    dataset_hash: str
    point_in_time_valid: bool
    spread_complete: bool
    leakage_checks_passed: bool
    decision: str
    reasons: list[str]

def validate_research_inputs(state: ResearchState) -> ResearchState:
    reasons: list[str] = []
    if not state.get("dataset_hash"): reasons.append("missing_dataset_hash")
    if state.get("point_in_time_valid") is not True: reasons.append("point_in_time_validation_failed")
    if state.get("spread_complete") is not True: reasons.append("historical_bid_ask_spread_incomplete")
    if state.get("leakage_checks_passed") is not True: reasons.append("leakage_checks_not_passed")
    return {"decision": "research_ready" if not reasons else "rejected", "reasons": reasons}

def build_research_graph():
    """Compile a deterministic graph that validates research prerequisites."""
    try:
        from langgraph.graph import END, START, StateGraph
    except ImportError as exc:
        raise RuntimeError('Install the "orchestration" extra to use LangGraph') from exc
    graph = StateGraph(ResearchState)
    graph.add_node("validate_research_inputs", validate_research_inputs)
    graph.add_edge(START, "validate_research_inputs")
    graph.add_edge("validate_research_inputs", END)
    return graph.compile()
