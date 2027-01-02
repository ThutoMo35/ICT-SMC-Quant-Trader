import pytest
from ict_smc_quant.exit_research import broker_trailing_preview

def preview(**patch):
    v=dict(side="buy",entry=100,initial_stop=99,previous_stop=99,target=105,
           bid=102.03,ask=102.08,atr=.2,tick_size=.1,point=.01,stops_level=20,freeze_level=10,
           max_spread=.2,quote_freshness_verified=True,inventory_verified=True)
    v.update(patch)
    return broker_trailing_preview(**v)

def test_preview_long_rounds_away_and_preserves_target():
    r=preview()
    assert r["status"]=="hypothetical_trail_preview"
    assert r["proposed_stop"]==101.4
    assert r["preserve_target"]==105
    assert not r["order_authority"] and not r["execution_authorized"]

def test_preview_short_rounds_away_and_never_loosens():
    r=preview(side="sell",entry=100,initial_stop=101,previous_stop=101,target=95,bid=97.92,ask=97.97)
    assert r["proposed_stop"]==98.6
    assert preview(side="sell",entry=100,initial_stop=101,previous_stop=98.5,target=95,bid=97.92,ask=97.97)["status"]=="hold"

@pytest.mark.parametrize("patch,reason",[
    ({"quote_freshness_verified":False},"unverified_quote_or_inventory"),
    ({"inventory_verified":False},"unverified_quote_or_inventory"),
    ({"previous_stop":100.03},"protection_off_grid"),
    ({"bid":102.03,"ask":102.4},"spread_too_wide"),
    ({"previous_stop":102},"existing_protection_in_freeze_zone"),
    ({"bid":98.5,"ask":98.6},"existing_protection_crossed"),
    ({"previous_stop":98.9},"invalid_or_loosened_protection"),
    ({"bid":100.7,"ask":100.8},"activation_or_step_not_met"),
])
def test_preview_abstains(patch,reason):
    r=preview(**patch)
    assert (r["status"],r["reason"],r["proposed_stop"])==("hold",reason,None)
