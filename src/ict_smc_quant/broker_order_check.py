"""Exact-account MetaTrader 5 order_check only; not an order or authorization.

MetaQuotes order-check validates a hypothetical request and margin. A zero
retcode is not a guarantee of a fill, strategy eligibility or risk authority.
"""
from datetime import datetime,timedelta,timezone
from math import isfinite
from .demo_ledger import _number,_utc,_digest,capture_demo_exposure,verify_demo_scope
from .broker_risk_preview import _tick
from .telemetry import stable_account_id
from .durable_risk import MAX_LIMITS

def _constant(api,name):
    v=getattr(api,name,None)
    if type(v) is not int or v<0:raise ValueError("broker constant unavailable: "+name)
    return v

def _execution_contract(api,symbol):
    info=api.symbol_info(symbol)
    if info is None or getattr(info,"name",None)!=symbol:raise ValueError("exact symbol unavailable")
    mode=getattr(info,"trade_exemode",None);flags=getattr(info,"filling_mode",None)
    # MQL5 documented symbol execution enum values 0..3 and filling flags
    # SYMBOL_FILLING_FOK=1, SYMBOL_FILLING_IOC=2. BOC is not a market fill.
    if type(mode) is not int or mode not in (0,1,2,3) or type(flags) is not int or not 0<=flags<=7:
        raise ValueError("unsupported execution or filling mode")
    if mode in (0,1) or flags&1:
        filling=_constant(api,"ORDER_FILLING_FOK")
    elif flags&2:
        filling=_constant(api,"ORDER_FILLING_IOC")
    elif mode==3:
        filling=_constant(api,"ORDER_FILLING_RETURN")
    else:raise ValueError("no supported market fill policy")
    return info,mode,flags,filling

def _scope_inventory(a,b):
    return all(a.get(k)==b.get(k) for k in ("account_id","account_mode","currency","balance","positions","orders","deals"))

def _echo_matches(result,request):
    echo=getattr(result,"request",None)
    if echo is None:return False
    for k,v in request.items():
        actual=getattr(echo,k,None)
        if type(v) is int and (type(actual) is not int or v!=actual):return False
        if type(v) is float and (type(actual) not in (int,float) or v!=actual):return False
        if isinstance(v,str) and actual!=v:return False
    # No pending order, modification, close-by or nonzero expiration fields.
    for k in ("order","position","position_by","expiration","stoplimit"):
        if getattr(echo,k,None)!=0:return False
    if "price" not in request and getattr(echo,"price",None)!=0:return False
    return True

def check_demo_candidate(api,config,*,valuation,decision,expected_inventory,clock=lambda:datetime.now(timezone.utc)):
    """Check only already-bound gross valuation/risk receipt; never send."""
    now=clock();_utc(now);account=verify_demo_scope(api,config)
    aid=stable_account_id("mt5",account.server,str(account.login))
    if (valuation.get("mode")!="READ_ONLY_DEMO_VALUATION" or decision.get("mode")!="READ_ONLY_RISK_ELIGIBILITY"
        or valuation.get("account_id")!=aid or decision.get("account_id")!=aid
        or valuation.get("execution_authorized") is not False or decision.get("execution_authorized") is not False
        or decision.get("persistent_risk_reservation_created") is not False
        or decision.get("valuation_receipt_id")!=valuation.get("valuation_receipt_id")
        or valuation.get("valuation_receipt_id")!=_digest({k:v for k,v in valuation.items() if k!="valuation_receipt_id"})
        or decision.get("eligibility_receipt_id")!=_digest({k:v for k,v in decision.items() if k!="eligibility_receipt_id"})
        or not 0<=(now-datetime.fromisoformat(valuation["observed_at"])).total_seconds()<=5
        or not 0<=(now-datetime.fromisoformat(decision["observed_at"])).total_seconds()<=5):
        raise ValueError("fresh same-account valuation and decision required")
    p=decision.get("projection")
    if not isinstance(p,dict) or p.get("all_values_gross_and_diagnostic") is not True:
        raise ValueError("gross risk evidence unavailable")
    for k,lim in (("candidate_gross_stop_fraction",MAX_LIMITS.trade_fraction),
                  ("aggregate_gross_stop_fraction",MAX_LIMITS.daily_loss_fraction),
                  ("projected_gross_leverage",MAX_LIMITS.gross_leverage)):
        v=_number(p.get(k),minimum=0)
        if v>lim or (k=="aggregate_gross_stop_fraction" and v==lim):raise ValueError("gross risk ceiling exceeded")
    _number(p.get("free_margin_after_estimate"),minimum=0)
    symbol=valuation["symbol"];side=valuation["side"]
    if side not in ("buy","sell"):raise ValueError("unsupported side")
    quote=(valuation["quote_time_ms"],valuation["bid"],valuation["ask"])
    if _tick(api,symbol,now)!=quote:raise ValueError("valuation quote changed")
    info,mode,flags,filling=_execution_contract(api,symbol)
    if any(getattr(info,k,None)!=v for k,v in valuation["contract_receipt"].items()):raise ValueError("valuation contract changed")
    inv=capture_demo_exposure(api,config,clock=clock)
    if not _scope_inventory(inv,expected_inventory):raise ValueError("inventory changed before order check")
    verify_demo_scope(api,config)
    request={"action":_constant(api,"TRADE_ACTION_DEAL"),"symbol":symbol,
             "volume":_number(valuation["volume"],minimum=0),
             "type":_constant(api,"ORDER_TYPE_BUY" if side=="buy" else "ORDER_TYPE_SELL"),
             "sl":_number(valuation["stop"],minimum=0),"tp":_number(valuation["target"],minimum=0),
             "type_time":_constant(api,"ORDER_TIME_GTC"),"type_filling":filling,
             "deviation":0,"magic":0,"comment":"ICTSMC check only"}
    if mode!=2:request["price"]=_number(valuation["entry"],minimum=0)
    stamp=clock()
    if not timedelta(0)<=stamp-now<=timedelta(seconds=5) or _tick(api,symbol,stamp)!=quote:raise ValueError("stale quote before check")
    verify_demo_scope(api,config)
    result=None;error=False
    try:
        # Only this function is called, never order_send.
        result=api.order_check(dict(request))
    except Exception:
        error=True
    # On account change do not associate a result with the previous identity.
    verify_demo_scope(api,config)
    end=clock();_utc(end)
    try:
        after=capture_demo_exposure(api,config,clock=clock)
        after_info,after_mode,after_flags,after_filling=_execution_contract(api,symbol)
        stable=(timedelta(0)<=end-stamp<=timedelta(seconds=5) and _scope_inventory(inv,after)
                and _tick(api,symbol,clock())==quote and (mode,flags,filling)==(after_mode,after_flags,after_filling)
                and all(getattr(after_info,k,None)==v for k,v in valuation["contract_receipt"].items()))
    except PermissionError:raise
    except (ValueError,TypeError,AttributeError,OverflowError,OSError):stable=False
    verify_demo_scope(api,config)
    code=getattr(result,"retcode",None)
    if type(code) is not int or code<0:code=None
    projections=None
    if result is not None:
        try:
            projections={k:_number(getattr(result,k,None)) for k in ("balance","equity","profit","margin","margin_free","margin_level")}
            if projections["margin"]<0:raise ValueError("negative projected used margin")
        except (ValueError,TypeError,AttributeError):projections=None
    echo=bool(result is not None and _echo_matches(result,request))
    if not stable:status="check_invalidated"
    elif error or result is None or code is None:status="check_unknown"
    elif not echo:status="check_echo_mismatch"
    elif code!=0:status="check_rejected"
    elif projections is None or projections["equity"]<=0 or projections["margin_free"]<0:status="check_unknown"
    else:status="check_passed"
    return {"schema":1,"mode":"READ_ONLY_DEMO_ORDER_CHECK","account_id":aid,
            "observed_at":_utc(clock()),"eligibility_receipt_id":decision["eligibility_receipt_id"],
            "valuation_receipt_id":valuation["valuation_receipt_id"],"inventory_receipt_id":valuation["inventory_receipt_id"],
            "precheck_inventory_digest":_digest(inv),"request":request,"quote_time_ms":quote[0],"filling_mode":filling,
            "execution_mode":mode,"contract_fill_flags":flags,"check_retcode":code,"check_status":status,
            "request_echo_matches":echo,"observations_stable":bool(stable),"projected":projections,
            "broker_check_passed":status=="check_passed","broker_risk_authorized":False,
            "execution_authorized":False,"order_submitted":False,"fill_verified":False}
