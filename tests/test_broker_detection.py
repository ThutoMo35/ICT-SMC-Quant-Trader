from types import SimpleNamespace
from ict_smc_quant.broker_detection import account_detection,symbol_detection
def test_account_enum_does_not_guess_business_model():
    api=SimpleNamespace(ACCOUNT_TRADE_MODE_DEMO=0,ACCOUNT_TRADE_MODE_CONTEST=1,ACCOUNT_TRADE_MODE_REAL=2,ACCOUNT_MARGIN_MODE_RETAIL_HEDGING=2)
    a=SimpleNamespace(trade_mode=1,margin_mode=2,trade_allowed=True)
    d=account_detection(api,a)
    assert d["account_mode"]=="contest" and d["margin_model"]=="retail_hedging"
    assert d["broker_execution_business_model"]=="unverified" and not d["execution_authorized"]
    assert account_detection(api,SimpleNamespace(trade_mode=999))["account_mode"]=="unknown"
def test_symbol_contract_requires_reported_properties():
    api=SimpleNamespace(SYMBOL_TRADE_EXECUTION_MARKET=2,SYMBOL_CALC_MODE_FOREX=0,SYMBOL_TRADE_MODE_FULL=4,SYMBOL_FILLING_FOK=1,SYMBOL_FILLING_IOC=2)
    x=SimpleNamespace(name="EURUSD.a",trade_exemode=2,trade_calc_mode=0,trade_mode=4,filling_mode=3,volume_min=.01,volume_max=10,volume_step=.01,trade_contract_size=100000,trade_tick_size=.00001)
    d=symbol_detection(api,x)
    assert d["status"]=="metadata_complete" and d["execution_mode_reported"]=="market"
    assert d["filling_flags_reported"]==["FOK","IOC"] and not d["execution_authorized"]
    x.volume_step=0
    assert symbol_detection(api,x)["status"]=="metadata_incomplete"


def test_mt5_exact_symbol_scope_is_read_only():
    import pytest
    from ict_smc_quant.broker_connection import MetaTrader5ReadOnlyAdapter,BrokerConnectionConfig,TerminalKind
    cfg=BrokerConnectionConfig(TerminalKind.MT5,"Demo","Server","123","ref",account_label="demo")
    account=SimpleNamespace(login=123,server="Server",trade_mode=0)
    info=SimpleNamespace(name="EURUSD.a",trade_exemode=2,trade_calc_mode=0,trade_mode=4,volume_min=.01,volume_max=10,volume_step=.01,trade_contract_size=100000,trade_tick_size=.00001)
    api=SimpleNamespace(ACCOUNT_TRADE_MODE_DEMO=0,SYMBOL_TRADE_EXECUTION_MARKET=2,SYMBOL_CALC_MODE_FOREX=0,SYMBOL_TRADE_MODE_FULL=4,
                        account_info=lambda:account,symbol_info=lambda s:info)
    adapter=MetaTrader5ReadOnlyAdapter();adapter._connected=True;adapter._mt5=api
    assert adapter.inspect_symbol("EURUSD.a",cfg)["status"]=="metadata_complete"
    with pytest.raises(ValueError,match="scope"):adapter.inspect_symbol("EURUSD",cfg)
    account.login=999
    with pytest.raises(ValueError,match="identity"):adapter.inspect_symbol("EURUSD.a",cfg)
