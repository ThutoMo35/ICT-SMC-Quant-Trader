"""The advisory helper must reject invalid geometry and honor activation inputs."""
from dataclasses import asdict
from math import isfinite
import json
import pytest

from ict_smc_quant import build_trade_plan


def plan(**changes):
    defaults=dict(direction="long",entry=100,structural_invalidation=98,
                  atr=1,account_equity=10000,risk_fraction=.01,
                  round_trip_cost_per_unit=.1)
    defaults.update(changes)
    return build_trade_plan(**defaults)


@pytest.mark.parametrize("field",[
    "entry","structural_invalidation","atr","account_equity","risk_fraction",
    "target_r","stop_atr_buffer","round_trip_cost_per_unit","break_even_at_r",
    "trail_activate_at_r","trail_atr_multiple",
])
@pytest.mark.parametrize("value",[float("nan"),float("inf"),float("-inf"),True,"1",10**400])
def test_invalid_numeric_parameter_rejected(field,value):
    with pytest.raises(ValueError):
        plan(**{field:value})


@pytest.mark.parametrize("change",[
    {"entry":0},{"atr":0},{"structural_invalidation":-1},{"account_equity":0},
    {"risk_fraction":0},{"risk_fraction":1},{"target_r":0},{"stop_atr_buffer":-1},
    {"round_trip_cost_per_unit":-1},{"break_even_at_r":0},{"break_even_at_r":-1},
    {"trail_activate_at_r":0},{"trail_activate_at_r":-1},
    {"trail_atr_multiple":0},{"trail_atr_multiple":-1},
    # A buffer cannot make a wrong-side invalidation valid.
    {"structural_invalidation":100.05},
    {"direction":"short","structural_invalidation":99.95},
    {"atr":1000},
    {"direction":"short","structural_invalidation":200},
    {"target_r":.001},
    {"break_even_at_r":.001},
    # Finite inputs can overflow or underflow the derived values.
    {"atr":1e308,"stop_atr_buffer":2},
    {"target_r":1e308},
    {"trail_activate_at_r":1e308},
    {"break_even_at_r":1e308},
    {"atr":2,"trail_atr_multiple":1e308},
    {"account_equity":5e-324,"risk_fraction":.01},
    {"entry":1e-300,"structural_invalidation":.9e-300,"atr":1e-301,
     "account_equity":1e308,"round_trip_cost_per_unit":0},
    {"entry":1e308,"structural_invalidation":.9e308,"atr":1e306,
     "round_trip_cost_per_unit":.1},
    {"entry":100,"structural_invalidation":99.99999999999999,
     "stop_atr_buffer":0,"round_trip_cost_per_unit":0,"target_r":.01},
])
def test_wrong_side_or_unrepresentable_plan_rejected(change):
    with pytest.raises(ValueError):
        plan(**change)


@pytest.mark.parametrize("direction,invalid,sign",[("long",98,1),("short",102,-1)])
def test_break_even_trigger_and_stop_are_distinct(direction,invalid,sign):
    base=dict(direction=direction,structural_invalidation=invalid,target_r=4)
    early=plan(**base,break_even_at_r=.25)
    late=plan(**base,break_even_at_r=3)
    for p,multiple in ((early,.25),(late,3)):
        assert p.break_even_trigger==pytest.approx(p.entry+sign*p.risk_per_unit*multiple)
        assert p.break_even_stop==pytest.approx(p.entry+sign*.1)
        assert sign*(p.break_even_trigger-p.break_even_stop)>0
        assert p.trailing_activation==pytest.approx(p.entry+sign*p.risk_per_unit*1.5)
        assert p.risk_per_unit==pytest.approx(abs(p.entry-p.stop_loss)+.1)
        assert p.reward_per_unit==pytest.approx(abs(p.take_profit-p.entry)-.1)
        assert p.reward_risk==pytest.approx(p.reward_per_unit/p.risk_per_unit)
        assert p.position_units*p.risk_per_unit==pytest.approx(p.risk_amount)
        assert all(isfinite(v) for k,v in asdict(p).items() if k!="direction")
        json.dumps(asdict(p),allow_nan=False)
    assert early.break_even_trigger!=late.break_even_trigger
    assert early.break_even_stop==late.break_even_stop
    assert early.trailing_activation==late.trailing_activation


@pytest.mark.parametrize("direction,invalid,sign",[("long",98,1),("short",102,-1)])
def test_zero_cost_zero_buffer_and_independent_trailing(direction,invalid,sign):
    p=plan(direction=direction,structural_invalidation=invalid,stop_atr_buffer=0,
           round_trip_cost_per_unit=0,trail_atr_multiple=.5,trail_activate_at_r=.75)
    assert p.stop_loss==invalid
    assert p.break_even_stop==p.entry
    assert p.break_even_trigger==pytest.approx(p.entry+sign*p.risk_per_unit)
    assert p.trailing_distance==.5
    assert p.trailing_activation==pytest.approx(p.entry+sign*.75*p.risk_per_unit)
    assert p.reward_risk==pytest.approx(2)
