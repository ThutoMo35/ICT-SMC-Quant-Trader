"""Predeclared date/episode scope, synthetic quotes only."""
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from dataclasses import asdict
import json
import pytest

pytest.importorskip("numpy")
pytest.importorskip("pandas")
from ict_smc_quant.quote_exit_replay import replay_episode, VARIANTS
from scripts.historical_quote_exit_validation import summarise, DAYS, MS

SYMBOL = "XRPUSDT"


def event(day, index=20, direction=1, unavailable=False):
    signal = datetime.fromisoformat(day).replace(tzinfo=timezone.utc) + timedelta(milliseconds=index*MS)
    start = int(signal.timestamp()*1000) + 2*MS
    end = start + 4*MS
    times = list(range(start, end+1, 5000)) if not unavailable else []
    # A loss or gain is not needed for scope tests; all actual synthetic
    # quote events are contiguous and the exit is at the planned horizon.
    bids = [100+direction*.3*i/max(1,len(times)-1) for i in range(len(times))]
    if times:
        results = replay_episode(times,bids,[b+.05 for b in bids],
                                 start_ms=start,end_ms=end,direction=direction,atr=1.)
    else:
        from ict_smc_quant.quote_exit_replay import ExitOutcome
        results = {v:ExitOutcome("missing_quotes") for v in VARIANTS}
    return dict(signal=signal.isoformat(),start_ms=start,end_ms=end,direction=direction,
                atr=1.,quotes=len(times),results={v:asdict(o) for v,o in results.items()})


def history():
    return [dict(symbol=SYMBOL, day=DAYS[0],episodes=[event(DAYS[0]),event(DAYS[0],27,-1)]),
            dict(symbol=SYMBOL, day=DAYS[1],episodes=[event(DAYS[1],89,unavailable=True)])]


def check_bad(rows, plan=DAYS):
    result=summarise(rows,SYMBOL,expected_days=plan)
    for arm in result.values():
        assert arm["summary_status"]=="invalid_history"
        assert arm["plan_coverage_verified"] is False
        assert arm["summary_reason"]=="invalid_date_or_episode_scope"
        assert arm["episodes"] is None and arm["trades"] is None
        assert all(m["profit_factor"] is None and m["mean_bps"] is None for m in arm["metrics"])
    json.dumps(result,allow_nan=False)


def test_exact_date_plan_keeps_unavailable_denominator():
    result=summarise(history(),SYMBOL,expected_days=DAYS)
    for arm in result.values():
        assert arm["plan_coverage_verified"] is True
        assert arm["observed_days"]==2
        assert arm["episodes"]==3
        assert arm["unavailable_episodes"]==1
        assert arm["trades"]==2
    assert json.loads(json.dumps(result,allow_nan=False))==result


def test_empty_observed_days_are_valid_not_missing():
    rows=[dict(symbol=SYMBOL,day=d,episodes=[]) for d in DAYS]
    assert all(a["plan_coverage_verified"] and a["summary_status"]=="empty"
               and a["observed_days"]==2 for a in summarise(rows,SYMBOL,expected_days=DAYS).values())
    check_bad(rows[:1])


@pytest.mark.parametrize("case", ["duplicate_day","missing_day","extra_day","reordered_days",
    "wrong_symbol","missing_day_id","null_day","invalid_day","mixed_scope",
    "dupe_episode","conflicting_episode","reversed_episodes","overlap","below_planned_spacing","wrong_signal_date",
    "wrong_start","wrong_end","off_grid","early_signal","late_signal","naive_signal",
    "nonutc_signal","missing_identity","bool_start","bool_end","bool_direction","bad_direction",
    "invalid_atr","zero_atr","bool_quotes","negative_quotes","scored_zero_quotes",
    "early_exit","late_exit","early_reference","unexpected_episode_date"])
def test_scope_corruption_is_not_a_partial_summary(case):
    rows=history()
    row=rows[0]
    e=row["episodes"][0]
    if case=="duplicate_day": rows.insert(1,deepcopy(row))
    elif case=="missing_day": rows.pop()
    elif case=="extra_day": rows.append(dict(symbol=SYMBOL,day="2024-03-15",episodes=[]))
    elif case=="reordered_days": rows.reverse()
    elif case=="wrong_symbol": rows[1]["symbol"]="ETHUSDT"
    elif case=="missing_day_id": del row["day"]
    elif case=="null_day": row["day"]=None
    elif case=="invalid_day": row["day"]="2024-02-30"
    elif case=="mixed_scope": del rows[1]["day"]
    elif case=="dupe_episode": row["episodes"].insert(1,deepcopy(e))
    elif case=="conflicting_episode": row["episodes"].insert(1,event(DAYS[0],20,-1))
    elif case=="reversed_episodes": row["episodes"].reverse()
    elif case=="overlap": row["episodes"][1]=event(DAYS[0],24)
    elif case=="below_planned_spacing": row["episodes"][1]=event(DAYS[0],26)
    elif case=="wrong_signal_date": e["signal"]=e["signal"].replace(DAYS[0],DAYS[1])
    elif case=="wrong_start": e["start_ms"]+=1
    elif case=="wrong_end": e["end_ms"]-=1
    elif case=="off_grid": e["signal"]=e["signal"].replace(":00+00:00",":01+00:00")
    elif case=="early_signal": row["episodes"][0]=event(DAYS[0],19)
    elif case=="late_signal": rows[1]["episodes"][0]=event(DAYS[1],90)
    elif case=="naive_signal": e["signal"]=e["signal"][:-6]
    elif case=="nonutc_signal": e["signal"]=e["signal"][:-6]+"+01:00"
    elif case=="missing_identity": del e["signal"]
    elif case=="bool_start": e["start_ms"]=True
    elif case=="bool_end": e["end_ms"]=False
    elif case=="bool_direction": e["direction"]=True
    elif case=="bad_direction": e["direction"]=0
    elif case=="invalid_atr": e["atr"]=float("inf")
    elif case=="zero_atr": e["atr"]=0
    elif case=="bool_quotes": e["quotes"]=True
    elif case=="negative_quotes": e["quotes"]=-1
    elif case=="scored_zero_quotes": e["quotes"]=0
    elif case in ("early_exit","late_exit","early_reference"):
        stamp={"early_exit":e["start_ms"]-1,"late_exit":e["end_ms"]+5001,
               "early_reference":e["end_ms"]-1}[case]
        for arm in e["results"].values(): arm["exit_time_ms"]=stamp
    elif case=="unexpected_episode_date": row["episodes"][0]=event(DAYS[1])
    check_bad(rows)


@pytest.mark.parametrize("plan",[[],[DAYS[0],DAYS[0]],list(reversed(DAYS)),
                                 [DAYS[0],"2024-02-30"],"2024-03-11",[None],{DAYS[0]}])
def test_invalid_predeclared_plan(plan):
    check_bad(history(),plan)


def test_unplanned_scoped_history_detects_duplicates_and_stays_unqualified():
    rows=history()
    r=summarise(rows,SYMBOL)
    assert all(a["plan_coverage_verified"] is False and a["observed_days"]==2 for a in r.values())
    r=summarise([rows[0],deepcopy(rows[0])],SYMBOL)
    assert all(a["summary_status"]=="invalid_history" for a in r.values())


def test_legacy_naked_pair_remains_usable_but_not_coverage_qualified():
    rows=[dict(symbol=SYMBOL,episodes=[{"results":event(DAYS[0])["results"]}])]
    r=summarise(rows,SYMBOL)
    assert all(a["summary_status"]=="valid" and a["plan_coverage_verified"] is False
               and a["observed_days"] is None for a in r.values())
    check_bad(rows)


def test_legacy_partial_identity_cannot_bypass_scope_validation():
    rows=[dict(symbol=SYMBOL,episodes=[event(DAYS[0])])]
    r=summarise(rows,SYMBOL)
    assert all(a["summary_status"]=="invalid_history" for a in r.values())


def test_other_symbol_is_not_counted_in_plan_scope():
    rows=history()
    rows.insert(1,dict(symbol="ETHUSDT",day=DAYS[0],episodes=[]))
    assert summarise(rows,SYMBOL,expected_days=DAYS)==summarise(history(),SYMBOL,expected_days=DAYS)
