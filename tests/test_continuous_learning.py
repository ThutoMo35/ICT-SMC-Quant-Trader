from datetime import datetime, timedelta, timezone
from ict_smc_quant.continuous_learning import Outcome, learn

NOW = datetime(2026, 12, 26, tzinfo=timezone.utc)

def outcomes(value, age=0, venue="A"):
    end = NOW - timedelta(days=age)
    return [Outcome(f"{venue}-{i}", "s", "BTC", "r", end-timedelta(days=i,hours=1), end-timedelta(days=i), value, venue, "15m", "v1") for i in range(80)]

def test_negative_edge_is_not_candidate():
    assert learn(outcomes(-.01), NOW)["groups"][0]["status"] == "nonpositive_edge"

def test_stale_evidence_is_insufficient():
    assert learn(outcomes(.01, 365), NOW)["groups"][0]["status"] == "insufficient_data"

def test_venues_are_isolated():
    result = learn(outcomes(.01)+outcomes(-.01, venue="B"), NOW)
    assert len(result["groups"]) == 2
    assert {g["status"] for g in result["groups"]} == {"shadow_candidate", "nonpositive_edge"}
    assert all(not g["execution_authorized"] for g in result["groups"])


def test_same_day_trades_do_not_create_independent_evidence():
    rows=[Outcome(str(i),"s","BTC","r",NOW-timedelta(hours=1),NOW,.01) for i in range(1000)]
    g=learn(rows,NOW)["groups"][0]
    assert g["n"]==1000 and g["day_blocks"]==1
    assert g["status"]=="insufficient_data" and not g["execution_authorized"]

def test_contexts_and_future_outcomes_are_separated():
    from dataclasses import replace
    rows=outcomes(.01)
    other=replace(rows[0],observation_id="other",side="sell",setup_type="fvg",horizon_bars=3)
    future=replace(rows[1],observation_id="future",issued_at=NOW,resolved_at=NOW+timedelta(days=1))
    groups=learn(rows+[other,future],NOW)["groups"]
    assert sorted(g["n"] for g in groups)==[1,80]
    assert all(not g["execution_authorized"] for g in groups)
    assert len(next(g for g in groups if g["n"]==80)["recent_learning_curve"])==30

def test_noisy_small_positive_mean_is_uncertain():
    from dataclasses import replace
    rows=[replace(o,net_return=.101 if i%2==0 else -.099) for i,o in enumerate(outcomes(.01))]
    g=learn(rows,NOW)["groups"][0]
    assert g["shrunk_net_return"]>0 and g["conservative_net_return"]<0
    assert g["status"]=="uncertain_edge"
