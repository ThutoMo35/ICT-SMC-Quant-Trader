"""Paired replay summary integrity; no market archive or broker access."""
from copy import deepcopy
from dataclasses import asdict
import json
import pytest

pytest.importorskip("numpy")
pytest.importorskip("pandas")
from ict_smc_quant.quote_exit_replay import ExitOutcome, VARIANTS, replay_episode
from scripts.historical_quote_exit_validation import summarise


def episode(prices=(100., 101., 102., 103.), spread=.05):
    times=[0,1000,2000,3000]
    replay=replay_episode(times,prices,[p+spread for p in prices],
                          start_ms=0,end_ms=3000,direction=1,atr=2/3)
    return {"results": {k:asdict(p) for k,p in replay.items()}}


def unavailable(status="missing_entry_or_exit"):
    return {"results": {v:asdict(ExitOutcome(status)) for v in VARIANTS}}


def synthetic(value, spread=0):
    # Aggregate arithmetic fixture, not a replay/fill claim.
    outcome=ExitOutcome("time_exit",100.,100.,3000,spread,(value,)*3,(value,)*3)
    return {"results": {v:asdict(outcome) for v in VARIANTS}}


def summary(*records):
    return summarise([{"symbol":"XRPUSDT","episodes":list(records)}],"XRPUSDT")


def assert_invalid(r):
    assert set(r)==set(VARIANTS)
    for arm in r.values():
        assert arm["summary_status"]=="invalid_history"
        assert arm["trades"] is None and arm["statuses"] is None
        assert arm["median_entry_spread_bps"] is None
        for metric in arm["metrics"]:
            assert metric["profit_factor_status"]=="invalid_history"
            assert all(metric[key] is None for key in ("mean_bps","win_rate","profit_factor","mean_net_r"))
    json.dumps(r,allow_nan=False)


def test_valid_paired_unavailable_and_spread_abstention_remain_distinct():
    r=summary(episode(),episode(spread=.5),unavailable())
    for v in VARIANTS:
        a=r[v]
        assert a["summary_status"]=="valid"
        assert a["episodes"]==3
        assert a["unavailable_episodes"]==1
        assert a["trades"]==(1 if v=="spread_gated_fixed" else 2)
        assert a["spread_abstentions"]==(1 if v=="spread_gated_fixed" else 0)
        assert a["statuses"]["missing_entry_or_exit"]==1
    json.dumps(r,allow_nan=False)


@pytest.mark.parametrize("kind", [
    "missing_arm","extra_arm","missing_result","malformed_result",
    "one_unavailable","different_unavailable","hidden_metrics_on_unavailable",
    "short_bps","long_r","no_bps","nonfinite_bps","nonfinite_r",
    "bool_bps","negative_spread","wrong_entry","wrong_spread",
    "invalid_exit","bool_time","later_exit","wrong_timed_status",
    "wrong_gated_fill","wrong_break_even","non_gated_abstain","gated_abstain_filled",
    "unknown_status","wrong_abstain_spread","nonmonotonic_costs",
])
def test_corruption_invalidates_all_arms_instead_of_scoring_survivors(kind):
    row=episode()
    a=row["results"]
    if kind=="missing_arm":del a["fixed_protection"]
    elif kind=="extra_arm":a["other"]=a["fixed_protection"]
    elif kind=="missing_result":del row["results"]
    elif kind=="malformed_result":row["results"]=[]
    elif kind=="one_unavailable":a["fixed_protection"]=asdict(ExitOutcome("missing_quotes"))
    elif kind=="different_unavailable":
        row=unavailable();row["results"]["fixed_protection"]=asdict(ExitOutcome("missing_quotes"))
    elif kind=="hidden_metrics_on_unavailable":
        row=unavailable();row["results"]["fixed_protection"]["net_bps"]=(0,0,0)
    elif kind=="short_bps":a["timed_reference"]["net_bps"]=(1,2)
    elif kind=="long_r":a["timed_reference"]["net_r"]=(1,2,3,4)
    elif kind=="no_bps":a["timed_reference"]["net_bps"]=()
    elif kind=="nonfinite_bps":a["timed_reference"]["net_bps"]=(float("nan"),2,1)
    elif kind=="nonfinite_r":a["timed_reference"]["net_r"]=(float("inf"),2,1)
    elif kind=="bool_bps":a["timed_reference"]["net_bps"]=(True,0,0)
    elif kind=="negative_spread":a["timed_reference"]["entry_spread_bps"]=-1
    elif kind=="wrong_entry":a["fixed_protection"]["entry"]*=2
    elif kind=="wrong_spread":a["fixed_protection"]["entry_spread_bps"]+=1
    elif kind=="invalid_exit":a["timed_reference"]["exit"]=0
    elif kind=="bool_time":a["timed_reference"]["exit_time_ms"]=True
    elif kind=="later_exit":a["fixed_protection"]["exit_time_ms"]=4000
    elif kind=="wrong_timed_status":a["timed_reference"]["status"]="stop"
    elif kind=="wrong_gated_fill":a["spread_gated_fixed"]["exit"]+=1
    elif kind=="wrong_break_even":a["break_even"]["exit"]+=1
    elif kind=="non_gated_abstain":a["fixed_protection"]=asdict(ExitOutcome("spread_abstention",entry_spread_bps=3))
    elif kind=="gated_abstain_filled":a["spread_gated_fixed"]["status"]="spread_abstention"
    elif kind=="unknown_status":a["timed_reference"]["status"]="unrecognized"
    elif kind=="wrong_abstain_spread":
        row=episode(spread=.5);row["results"]["spread_gated_fixed"]["entry_spread_bps"]+=1
    elif kind=="nonmonotonic_costs":a["timed_reference"]["net_bps"]=(1,2,3)
    assert_invalid(summary(episode(),row))


@pytest.mark.parametrize("records,expected", [
    ((), "undefined_no_trades"),
    ((synthetic(2),), "undefined_no_losses"),
    ((synthetic(0),), "undefined_flat"),
    ((synthetic(-2),), "defined"),
    ((unavailable(),), "undefined_no_trades"),
])
def test_profit_factor_null_reason_is_explicit(records,expected):
    q=summary(*records)["timed_reference"]
    assert q["summary_status"]==("empty" if not records else "valid")
    for m in q["metrics"]:
        assert m["profit_factor_status"]==expected
        assert m["profit_factor"]==(0. if expected=="defined" else None)


def test_profit_factor_exact_ratio_when_component_sums_overflow():
    q=summary(*(synthetic(x) for x in (1e308,1e308,-1e308,-1e308)))["timed_reference"]
    for m in q["metrics"]:
        assert m["profit_factor_status"]=="defined"
        assert m["profit_factor"]==1.
        assert m["mean_bps"]==0.
    json.dumps(q,allow_nan=False)


def test_unrepresentable_profit_factor_is_distinct_from_absent_losses():
    q=summary(synthetic(1e308),synthetic(-1e-300))["timed_reference"]
    for m in q["metrics"]:
        assert m["profit_factor_status"]=="unrepresentable"
        assert m["profit_factor"] is None
        assert m["mean_bps"]==5e307
    json.dumps(q,allow_nan=False)


def test_json_roundtrip_keeps_real_replay_summary_unchanged():
    rows=[episode(),episode(prices=(100.,98.,99.,100.)),episode(spread=.5),unavailable()]
    assert summary(*rows)==summary(*json.loads(json.dumps(rows,allow_nan=False)))


def test_underflowed_positive_profit_factor_is_not_reported_as_zero_wins():
    q=summary(synthetic(1e-300),synthetic(-1e308))["timed_reference"]
    assert q["metrics"][0]["profit_factor"] is None
    assert q["metrics"][0]["profit_factor_status"]=="unrepresentable"


@pytest.mark.parametrize("bad", [
    None, [None], [{"episodes":[]}], [{"symbol":"XRPUSDT"}],
    [{"symbol":"XRPUSDT","episodes":None}], [{"symbol":"XRPUSDT","episodes":[None]}],
])
def test_invalid_history_shape_is_controlled(bad):
    assert_invalid(summarise(bad,"XRPUSDT"))


@pytest.mark.parametrize("status", ["missing_quotes","invalid_quote_path",
    "missing_entry_or_exit","uncovered_quote_gap","invalid_protection",
    "entry_protection_crossed","unrepresentable_metrics"])
def test_all_canonical_unavailable_reasons_are_retained(status):
    r=summary(unavailable(status))
    assert all(o["summary_status"]=="valid" and o["unavailable_episodes"]==1
               and o["statuses"]=={status:1} for o in r.values())


def test_real_replay_break_even_and_same_ms_history_remain_eligible():
    # Explicit same-ms events allow a break-even stop before a later
    # target. The report must not deduplicate by event timestamp.
    replay=replay_episode([0,1000,1000,3000],[100,101.2,100.15,103],
        [100.05,101.25,100.2,103.05],start_ms=0,end_ms=3000,direction=1,atr=2/3)
    assert replay["break_even"].status=="break_even_stop"
    assert replay["fixed_protection"].status=="target"
    r=summary({"results":{v:asdict(o) for v,o in replay.items()}})
    assert all(o["summary_status"]=="valid" and o["trades"]==1 for o in r.values())
