"""Terminal-reported account and instrument facts; never infer ECN/STP/market-maker status."""
from math import isfinite
from datetime import datetime,timezone

def enum_value(api,value,mapping):
    if value is None:return "unknown"
    for name,label in mapping.items():
        code=getattr(api,name,None)
        if code is not None and value==code:return label
    return "unknown"

def account_detection(mt5,account,terminal=None):
    mode=enum_value(mt5,getattr(account,"trade_mode",None),{"ACCOUNT_TRADE_MODE_DEMO":"demo","ACCOUNT_TRADE_MODE_CONTEST":"contest","ACCOUNT_TRADE_MODE_REAL":"real"})
    margin=enum_value(mt5,getattr(account,"margin_mode",None),{"ACCOUNT_MARGIN_MODE_RETAIL_NETTING":"retail_netting","ACCOUNT_MARGIN_MODE_EXCHANGE":"exchange_margin_netting","ACCOUNT_MARGIN_MODE_RETAIL_HEDGING":"retail_hedging"})
    return dict(platform="MT5",account_mode=mode,margin_model=margin,
        broker_execution_business_model="unverified",legal_entity="unverified",regulatory_status="unverified",
        terminal_reported_trade_allowed=getattr(account,"trade_allowed",None) is True,
        terminal_reported_ea_allowed=getattr(account,"trade_expert",None) is True,
        terminal_reported_connected=getattr(terminal,"connected",None) is True if terminal is not None else None,
        local_execution_mode="read_only_demo_validation",execution_authorized=False,
        observed_at=datetime.now(timezone.utc).isoformat())

def symbol_detection(mt5,info):
    if info is None:raise ValueError("Exact broker symbol was not found")
    mode=enum_value(mt5,getattr(info,"trade_exemode",None),{
        "SYMBOL_TRADE_EXECUTION_REQUEST":"request","SYMBOL_TRADE_EXECUTION_INSTANT":"instant",
        "SYMBOL_TRADE_EXECUTION_MARKET":"market","SYMBOL_TRADE_EXECUTION_EXCHANGE":"exchange"})
    trade=enum_value(mt5,getattr(info,"trade_mode",None),{"SYMBOL_TRADE_MODE_DISABLED":"disabled","SYMBOL_TRADE_MODE_LONGONLY":"long_only",
        "SYMBOL_TRADE_MODE_SHORTONLY":"short_only","SYMBOL_TRADE_MODE_CLOSEONLY":"close_only","SYMBOL_TRADE_MODE_FULL":"full"})
    calc=enum_value(mt5,getattr(info,"trade_calc_mode",None),{
        "SYMBOL_CALC_MODE_FOREX":"forex","SYMBOL_CALC_MODE_FOREX_NO_LEVERAGE":"forex_no_leverage",
        "SYMBOL_CALC_MODE_FUTURES":"futures","SYMBOL_CALC_MODE_CFD":"cfd","SYMBOL_CALC_MODE_CFDINDEX":"index_cfd",
        "SYMBOL_CALC_MODE_CFDLEVERAGE":"leveraged_cfd","SYMBOL_CALC_MODE_EXCH_STOCKS":"exchange_stock",
        "SYMBOL_CALC_MODE_EXCH_FUTURES":"exchange_futures","SYMBOL_CALC_MODE_EXCH_OPTIONS":"exchange_options",
        "SYMBOL_CALC_MODE_EXCH_BONDS":"exchange_bonds"})
    numbers={}
    for name in ("volume_min","volume_max","volume_step","trade_contract_size","trade_tick_size","trade_tick_value",
                 "point","trade_stops_level","trade_freeze_level","spread"):
        value=getattr(info,name,None)
        numbers[name]=value if type(value) in (int,float) and isfinite(value) and value>=0 else None
    filling=getattr(info,"filling_mode",None)
    filling_options=[]
    for const,label in (("SYMBOL_FILLING_FOK","FOK"),("SYMBOL_FILLING_IOC","IOC"),("SYMBOL_FILLING_BOC","BOC")):
        flag=getattr(mt5,const,None)
        if type(filling) is int and type(flag) is int and flag>0 and filling&flag:filling_options.append(label)
    critical=("volume_min","volume_max","volume_step","trade_contract_size","trade_tick_size")
    complete=all(numbers[k] is not None and numbers[k]>0 for k in critical) and numbers["volume_min"]<=numbers["volume_max"] and mode!="unknown" and calc!="unknown" and trade!="unknown"
    return dict(symbol=str(getattr(info,"name","")),execution_mode_reported=mode,trade_mode_reported=trade,
                calculation_mode_reported=calc,filling_mode_raw=filling if type(filling) is int else None,
                filling_flags_reported=filling_options,base_currency=getattr(info,"currency_base",None),profit_currency=getattr(info,"currency_profit",None),
                margin_currency=getattr(info,"currency_margin",None),contract=numbers,status="metadata_complete" if complete else "metadata_incomplete",
                broker_execution_business_model="unverified",execution_authorized=False)
