from datetime import datetime,timedelta,timezone
import pytest
from ict_smc_quant.order_simulation import Quote,simulate_limit
from ict_smc_quant.validation import spread_adjusted_return
from test_labeling import bar,setup,spreads
from ict_smc_quant.labeling import triple_barrier_label,TripleBarrierConfig

def label(bars, **kw):
    return triple_barrier_label(kw.pop("candidate",setup()),bars,entry_mid=kw.pop("entry_mid",1),entry_spread=.0002,spreads=spreads(bars),**kw)

def test_wrong_entry():
    with pytest.raises(ValueError): label([bar(1)],entry_mid=.99)

def test_wrong_stop():
    with pytest.raises(ValueError): label([bar(1)],candidate=setup(invalidation=1.02))

def test_gap_stop():
    x=label([bar(1),bar(2,o=.95,h=.96,l=.94,c=.95)])
    assert x.exit_price==pytest.approx(.9499)

def test_censored():
    assert label([bar(1)]).outcome=="censored"

def test_trailing_next_bar():
    x=label([bar(1,h=1.03,l=.99,c=1.025),bar(2,o=1.01,h=1.02,l=1,c=1.01)],config=TripleBarrierConfig(take_profit_r=5,trailing_distance_r=.5))
    assert x.outcome=="stop_loss" and x.exit_price==pytest.approx(1.0099)

def test_bad_exit():
    with pytest.raises(ValueError): spread_adjusted_return(1,1,1,0,3)

def test_limit_quote_side_and_expiry():
    t=datetime(2026,1,1,tzinfo=timezone.utc)
    kw=dict(side="buy",limit=1,submitted_at=t,expires_at=t+timedelta(seconds=3),stop=.9,target=1.2,max_spread=.03)
    assert simulate_limit([Quote(t+timedelta(seconds=1),.99,1.01)],**kw)[0]=="unresolved"
    assert simulate_limit([Quote(t+timedelta(seconds=2),.99,1)],**kw)==("hypothetical_touch",1)
    assert simulate_limit([Quote(t+timedelta(seconds=3),.99,1)],**kw)[0]=="expired"


def test_label_trailing_cannot_arm_before_initial_risk():
    # Same first completed bar gives only a small favorable move. The
    # second bar touches the old eager trail, not the initial stop.
    bars=[bar(1,h=1.008,l=.999,c=1.007),bar(2,o=1.001,h=1.008,l=.997,c=1.006)]
    result=label(bars,config=TripleBarrierConfig(take_profit_r=5,trailing_distance_r=.2))
    assert result.outcome=="censored"
    eager=label(bars,config=TripleBarrierConfig(take_profit_r=5,trailing_distance_r=.2,trailing_activation_r=0,trailing_step_r=0))
    assert eager.outcome=="stop_loss"
