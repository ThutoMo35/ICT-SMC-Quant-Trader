import pytest

def test_backprop_deferred_without_resource_budget():
    from ict_smc_quant.ml_catalogue import backprop_walk_forward
    assert backprop_walk_forward([],resources={"training_allowed":False})["status"]=="deferred_resource_limits"

def test_bundled_backprop_runs_if_ml_extra_installed():
    pytest.importorskip("sklearn")
    from datetime import datetime,timezone
    from ict_smc_quant.replay import _bundled_rows
    from ict_smc_quant.historical_data import parse_binance_usdm_klines
    from ict_smc_quant.ml_catalogue import backprop_walk_forward
    bars=parse_binance_usdm_klines(_bundled_rows(),symbol="BTCUSDT",interval="15m",
        retrieved_at=datetime(2026,12,26,0,0,2,tzinfo=timezone.utc),require_contiguous=True).bars
    r=backprop_walk_forward(bars,resources={"training_allowed":True,"workers":1,"memory_bytes":2**30},epochs=2)
    assert r["status"]=="research_only" and len(r["folds"])==6
    assert all(len(f["curve"])==2 and 0<=f["test_brier"]<=1 for f in r["folds"])
    assert not r["execution_authorized"] and not r["promotion_allowed"]
