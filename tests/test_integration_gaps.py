"""Discover new runtime switches automatically and exercise the real consumer path."""
from inspect import signature

import pytest

from ict_smc_quant.paper_review import explain_decision
from ict_smc_quant.telemetry import TelemetryStore
from ict_smc_quant.unified_runtime import UnifiedRuntime
from test_paper_ledger import with_store
from test_unified_runtime import cycle


GATES = [key for key in signature(UnifiedRuntime.cycle).parameters if key.startswith("require_")]


def test_all_declared_gates_have_distinct_policy_fields(tmp_path):
    store = TelemetryStore(tmp_path/"policy.sqlite")
    control = cycle(with_store(store))
    assert control["status"] == "paper_pending"
    defaults = control["paper_decision_receipt"]["policy"]["required_gates"]
    assert defaults == control["paper_cycle_receipt"]["policy"]["required_gates"]
    assert GATES and len(defaults) == len(GATES) and all(v is False for v in defaults.values())
    seen = set()
    for gate in GATES:
        result = cycle(with_store(store, cohort=gate), **{gate: True})
        policy = result["paper_cycle_receipt"]["policy"]["required_gates"]
        assert policy.keys() == defaults.keys(), gate
        changed = [k for k, v in policy.items() if v is True]
        assert len(changed) == 1 and changed[0] not in seen, gate
        seen.add(changed[0])
    assert seen == defaults.keys()


@pytest.mark.parametrize("gate", GATES)
def test_missing_context_reaches_review_without_reservation(tmp_path, gate):
    # This fixture would otherwise be accepted. It lacks qualifying optional
    # context. New switches require a meaningful negative case at integration.
    store = TelemetryStore(tmp_path/"review.sqlite")
    rt = with_store(store)
    result = cycle(rt, **{gate: True})
    assert result["status"] == "abstain" and result["paper_cycle_persistence"] == "recorded"
    assert not rt.issued and not rt.engine.events and rt.book.snapshot.reserved_loss == 0
    assert not store.paper_performance()["decision_count"]
    reason = result["trace"]["reason"]
    report = TelemetryStore(store.path).paper_decision_coverage()
    assert report["groups"][0]["reason_counts"] == {reason: 1}
    review = explain_decision(result)
    assert review["facts"]["decision"] and review["references"]["decision"] == ["trace.reason"]
    assert review["execution_authorized"] is False


def test_unknown_decision_and_execution_claim_remain_refused():
    from test_unified_runtime import runtime
    result = cycle(runtime(), strategy_rule="unknown")
    assert "strategy rule" in explain_decision(result)["facts"]["decision"]
    with pytest.raises(ValueError):
        explain_decision(dict(result, execution_authorized=True))
    with pytest.raises(ValueError):
        explain_decision(dict(result, trace=dict(result["trace"], reason="unverified_claim")))
