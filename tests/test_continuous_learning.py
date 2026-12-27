from datetime import datetime, timedelta, timezone
from ict_smc_quant.continuous_learning import Outcome, learn

NOW = datetime(2026, 12, 26, tzinfo=timezone.utc)

def outcomes(value, age=0, venue="A"):
    end = NOW - timedelta(days=age)
    return [Outcome(f"{venue}-{i}", "s", "BTC", "r", end-timedelta(hours=1), end, value, venue, "15m", "v1") for i in range(40)]

def test_negative_edge_is_not_candidate():
    assert learn(outcomes(-.01), NOW)["groups"][0]["status"] == "nonpositive_edge"

def test_stale_evidence_is_insufficient():
    assert learn(outcomes(.01, 365), NOW)["groups"][0]["status"] == "insufficient_data"

def test_venues_are_isolated():
    result = learn(outcomes(.01)+outcomes(-.01, venue="B"), NOW)
    assert len(result["groups"]) == 2
    assert {g["status"] for g in result["groups"]} == {"shadow_candidate", "nonpositive_edge"}
    assert all(not g["execution_authorized"] for g in result["groups"])
