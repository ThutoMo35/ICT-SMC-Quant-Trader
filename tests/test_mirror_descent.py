import pytest
from ict_smc_quant.mirror_descent import update,replay

def test_simplex_and_preference():
    w=update([.5,.5],[0,1])
    assert sum(w)==pytest.approx(1)
    assert w[0]>w[1]>0

def test_causal_replay():
    r=replay([[0,1],[0,1]])
    assert r["history"][0]["weights_before"]==[.5,.5]
    assert r["history"][0]["cumulative_loss"]==.5
    assert r["history"][1]["weights_before"]==r["history"][0]["weights_after"]
    assert r["execution_authorized"] is False

def test_invalid():
    for w,g in [([0,1],[0,1]),([.5,.5],[float("nan"),0]),([1],[0,1])]:
        with pytest.raises(ValueError): update(w,g)
