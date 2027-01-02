from datetime import datetime,timezone,timedelta
from ict_smc_quant.contracts import MarketBar
from ict_smc_quant.structure_context import structure

def test_market_structure_labels_are_scoped_explained_and_causal():
    t=datetime(2026,1,1,tzinfo=timezone.utc);step=timedelta(minutes=15)
    bars=[MarketBar("X","SIM","15m",t+i*step,t+(i+1)*step,100,101,99,100) for i in range(45)]
    s=structure(bars,as_of=bars[-1].received_at)
    labels=s["market_structure_labels"]
    assert {"ERL","IRL","EQ","EQ_PRICE"}<={v["code"] for v in labels}
    assert all(v["description"] and not v["execution_authorized"] and v["timeframe"]=="15m" for v in labels)
    assert all(datetime.fromisoformat(v["available_at"])<=bars[-1].received_at for v in labels)


def test_structure_rejects_late_receipt():
    from dataclasses import replace
    import pytest
    t=datetime(2026,1,1,tzinfo=timezone.utc);step=timedelta(minutes=15)
    bars=[MarketBar("X","SIM","15m",t+i*step,t+(i+1)*step,100,101,99,100) for i in range(45)]
    as_of=bars[-1].received_at
    bars[0]=replace(bars[0],received_at=as_of+step)
    with pytest.raises(ValueError):structure(bars,as_of=as_of)
