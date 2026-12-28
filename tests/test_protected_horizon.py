from datetime import datetime,timedelta,timezone
import pytest
from ict_smc_quant.contracts import MarketBar
from ict_smc_quant.protected_horizon import protect, aggregate_h4, signals, select_development, weekly_lower, heldout_pass

T=datetime(2023,1,1,tzinfo=timezone.utc)
def bar(i,o,h,l,c):
    t=T+timedelta(hours=i)
    return MarketBar("X","SIM","1h",t,t+timedelta(hours=1,seconds=1),o,h,l,c)

def test_stop_first_ambiguity_and_gap():
    p,_,reason,amb=protect([bar(0,100,104,96,101)],1,100,2)
    assert (p,reason,amb)==(98,"stop",True)
    p,_,reason,amb=protect([bar(0,103,106,102,103)],-1,100,2)
    assert (p,reason,amb)==(103,"gap_stop",False)

def test_causal_signals_and_aggregation():
    b=[bar(i,100+i*.01,101+i*.01,99+i*.01,100.1+i*.01) for i in range(240)]
    assert signals(b[:220])==signals(b)[:20]
    assert len(aggregate_h4(b))==60
    assert aggregate_h4(b)[0].received_at==b[3].received_at
    with pytest.raises(ValueError):
        aggregate_h4(b[1:])

def metric(**kw):
    return dict(trades=30,mean_log_account_proxy=.001,profit_factor=1.2,sharpe_ratio=1,max_closed_trade_drawdown=.02)|kw

def test_selection_requires_each_half_positive_and_not_test():
    a=dict(rule="a",timeframe="1h",halves=[{"20":metric()},{"20":metric(mean_log_account_proxy=-.01)}],pooled={"20":metric()},test={"20":metric(mean_log_account_proxy=1)})
    b=dict(rule="b",timeframe="4h",halves=[{"20":metric()},{"20":metric()}],pooled={"20":metric()},test={"20":metric(mean_log_account_proxy=-1)})
    assert select_development([a,b])["rule"]=="b"
    assert not heldout_pass(metric(),0)
    assert heldout_pass(metric(),.0001)
    assert weekly_lower([],T,T+timedelta(days=84))==0
