import pytest
from ict_smc_quant.financial_language import resolve_symbol, analyze

@pytest.mark.parametrize("alias,expected",[("Cable","GBPUSD"),("EUR/USD","EURUSD"),("BTC/USDT","BTCUSDT"),("gold","XAUUSD")])
def test_alias(alias,expected):
    assert resolve_symbol(alias)==expected

def test_broker_mapping():
    with pytest.raises(ValueError):
        resolve_symbol("EURUSDm")
    assert resolve_symbol("EURUSDm",{"EURUSDm":"EURUSD"})=="EURUSD"

def test_language():
    result=analyze("Cable FVG and NFP; US100; greenback")
    assert result["instruments"]==["GBPUSD"]
    assert result["families"]==["NASDAQ100"]
    assert set(result["terms"])=={"FVG","NFP"}
    assert result["currencies"]==["USD"]
    assert not result["execution_authorized"]

def test_ambiguous():
    for alias in ("US100","loonie","bitcoin","USD"):
        with pytest.raises(ValueError):
            resolve_symbol(alias)
