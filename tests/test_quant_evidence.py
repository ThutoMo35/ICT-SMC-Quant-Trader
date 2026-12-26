from datetime import datetime,timezone,timedelta
from dataclasses import replace
import pytest
from ict_smc_quant.contracts import MarketBar
from ict_smc_quant.quant_evidence import ema_features,volume_profile,mean_reversion_fit

def test_ema_warmup_and_causality():
    t=datetime(2026,1,1,tzinfo=timezone.utc)
    bars=[MarketBar("EURUSD","synthetic","M5",t+timedelta(minutes=i*5),t+timedelta(minutes=i*5),1,1,1,1) for i in range(20)]
    result=ema_features(bars,bars[-1].received_at)
    assert result[5]==1 and result[20]==1 and result[50] is None
    bars[0]=replace(bars[0],received_at=t+timedelta(days=1))
    with pytest.raises(ValueError): ema_features(bars,bars[-1].received_at)

def test_profile():
    result=volume_profile([(100,2),(101,8),(100,1)],1,volume_kind="exchange_traded")
    assert result["poc_tick"]==101 and result["hvn_ticks"]==(101,)
    with pytest.raises(ValueError): volume_profile([(100,2)],1,volume_kind="tick")

def test_reversion():
    assert mean_reversion_fit([1]*20)["status"]=="constant"
    assert mean_reversion_fit(list(range(20)))["equilibrium"] is None
