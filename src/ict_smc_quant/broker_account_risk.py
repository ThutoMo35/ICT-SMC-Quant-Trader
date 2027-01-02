"""Read-only aggregate MT5 demo-account risk evidence, not an order gate."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from math import fsum, isfinite
from zoneinfo import ZoneInfo

from .broker_risk_preview import _grid, _positive, _tick
from .demo_ledger import capture_demo_exposure, verify_demo_scope, _number, _utc, _digest

RISK_ZONE = ZoneInfo("Africa/Gaborone")
MAX_VALUATIONS = 50
MAX_RISK_AGE = 5


def policy_day(instant):
    _utc(instant)
    local = instant.astimezone(RISK_ZONE)
    return local.date().isoformat(), local.replace(hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc)


def _constant(api, name):
    result = getattr(api, name, None)
    return result if type(result) is int else None


def _matches(api, value, names):
    return type(value) is int and any(value == x for n in names if (x := _constant(api, n)) is not None)


def _side(api, kind, row):
    code=row["type"]
    if kind=="position":
        buy=("POSITION_TYPE_BUY",);sell=("POSITION_TYPE_SELL",)
    else:
        # Stop-limit has distinct trigger and limit prices absent from the inventory.
        buy=("ORDER_TYPE_BUY_LIMIT","ORDER_TYPE_BUY_STOP")
        sell=("ORDER_TYPE_SELL_LIMIT","ORDER_TYPE_SELL_STOP")
    b,s=_matches(api,code,buy),_matches(api,code,sell)
    if b==s:
        raise ValueError("unsupported_or_ambiguous_order_type")
    return "buy" if b else "sell"


def _sum_or_none(rows, field):
    if any(row.get(field) is None for row in rows):return None
    try:
        result=fsum(row[field] for row in rows)
        return result if isfinite(result) else None
    except OverflowError:
        return None


def _day_deals(inventory, start):
    low=int(start.timestamp()*1000)
    return [d for d in inventory["deals"] if d["time_msc"]>=low]


def classify_deals(api, inventory, day_start):
    """Broker-reported deal ledger, separating nontrade/ambiguous cash flow.

    Daily history does not establish opening equity or comprehensive costs.
    """
    trade=[];nontrade=[];unknown=[]
    cash_names=("DEAL_TYPE_BALANCE","DEAL_TYPE_CREDIT","DEAL_TYPE_CHARGE",
                "DEAL_TYPE_CORRECTION","DEAL_TYPE_BONUS","DEAL_TYPE_COMMISSION",
                "DEAL_TYPE_COMMISSION_DAILY","DEAL_TYPE_COMMISSION_MONTHLY",
                "DEAL_TYPE_COMMISSION_AGENT_DAILY","DEAL_TYPE_COMMISSION_AGENT_MONTHLY",
                "DEAL_TYPE_INTEREST","DEAL_TYPE_DIVIDEND","DEAL_TYPE_DIVIDEND_FRANKED",
                "DEAL_TYPE_TAX")
    for d in _day_deals(inventory,day_start):
        amount=fsum(d[k] for k in ("profit","commission","swap","fee"))
        if not isfinite(amount):raise ValueError("deal sum overflow")
        is_trade=_matches(api,d["type"],("DEAL_TYPE_BUY","DEAL_TYPE_SELL"))
        is_nontrade=_matches(api,d["type"],cash_names)
        if is_trade and not is_nontrade:trade.append(amount)
        elif is_nontrade and not is_trade:nontrade.append(amount)
        else:unknown.append(amount)
    return {"trade_deals":len(trade),"nontrade_deals":len(nontrade),"unknown_deals":len(unknown),
            "reported_trade_net":fsum(trade),"reported_nontrade_net":fsum(nontrade),
            "unclassified_net":fsum(unknown),"history_completeness_verified":False}


def _valuation(api, config, kind, row, currency, now, quotes, contracts):
    result={"kind":kind,"ticket":row["ticket"],"symbol":row["symbol"],
            "side":None,"volume":row["volume"],"stop":row["stop"],"target":row["target"],
            "reference_price":None,"gross_stop_loss":None,"gross_notional_account":None,
            "estimated_pending_margin":None,"blockers":[]}
    symbol=row["symbol"]
    try:
        side=_side(api,kind,row);result["side"]=side
        scope=verify_demo_scope(api,config)
        if scope.currency!=currency:raise PermissionError("account currency changed")
        if symbol not in contracts:
            info=api.symbol_info(symbol)
            if info is None or info.name!=symbol:raise ValueError("exact_contract_unavailable")
            # Capture immutable relevant fields so mutable API fixtures cannot mask changes.
            fields=("name","volume_min","volume_max","volume_step","trade_tick_size","trade_calc_mode","trade_contract_size","currency_profit")
            contract={k:getattr(info,k,None) for k in fields}
            quote=_tick(api,symbol,now)
            contracts[symbol]=contract;quotes[symbol]=quote
        info=contracts[symbol];_,bid,ask=quotes[symbol]
        volume=_positive(row["volume"])
        step=_positive(info["volume_step"]);price_step=_positive(info["trade_tick_size"])
        if not _positive(info["volume_min"])<=volume<=_positive(info["volume_max"]) or not _grid(volume,step):
            raise ValueError("inventory_volume_outside_contract")
        # A position is already included in equity at its current mark. Estimate
        # additional stop loss from liquidation-side quote; pending intent uses
        # its reported entry, not a fabricated fill.
        ref=(bid if side=="buy" else ask) if kind=="position" else _positive(row["open"])
        result["reference_price"]=ref
        if not _grid(ref,price_step):
            raise ValueError("reference_price_off_grid")
        if info["currency_profit"]==currency and _matches(api,info["trade_calc_mode"],("SYMBOL_CALC_MODE_FOREX","SYMBOL_CALC_MODE_FOREX_NO_LEVERAGE")):
            result["gross_notional_account"]=_positive(ref*volume*_positive(info["trade_contract_size"]))
        else:result["blockers"].append("account_currency_notional_unverified")
        action=_constant(api,"ORDER_TYPE_BUY" if side=="buy" else "ORDER_TYPE_SELL")
        if action is None:raise ValueError("broker_valuation_constant_unavailable")
        # Margin estimator is reported separately; existing account free margin
        # already reflects broker's actual margin. Never subtract it twice.
        if kind=="order":
            verify_demo_scope(api,config)
            result["estimated_pending_margin"]=_positive(api.order_calc_margin(action,symbol,volume,ref))
            verify_demo_scope(api,config)
        if row["target"]<=0:result["blockers"].append("target_missing")
        elif not _grid(row["target"],price_step):result["blockers"].append("target_off_grid")
        elif (side=="buy" and row["target"]<=ref) or (side=="sell" and row["target"]>=ref):
            result["blockers"].append("target_crossed_or_wrong_side")
        if row["stop"]<=0:
            result["blockers"].append("unprotected_stop_missing")
            return result
        if not _grid(row["stop"],price_step):
            result["blockers"].append("stop_off_grid")
            return result
        if (side=="buy" and row["stop"]>=ref) or (side=="sell" and row["stop"]<=ref):
            result["blockers"].append("stop_crossed_or_wrong_side")
            return result
        verify_demo_scope(api,config)
        loss=_number(api.order_calc_profit(action,symbol,volume,ref,row["stop"]))
        verify_demo_scope(api,config)
        if loss>=0:raise ValueError("broker_stop_valuation_inconsistent")
        result["gross_stop_loss"]=-loss
    except PermissionError:
        raise
    except (ValueError,TypeError,AttributeError,OverflowError,OSError):
        # Stable actionable class, no raw terminal error or secret disclosure.
        result["blockers"].append("broker_inventory_valuation_unavailable")
    return result


def capture_account_risk(api,config,*,clock=lambda:datetime.now(timezone.utc)):
    """Double-observed read-only inventory and per-item valuation.

    Invalid/unsupported item valuations remain unknown rather than silently zero.
    Scope or consistency changes reject the whole capture.
    """
    first=capture_demo_exposure(api,config,clock=clock)
    observed=clock();_utc(observed)
    day,day_start=policy_day(observed)
    items=[("position",r) for r in first["positions"]]+[("order",r) for r in first["orders"]]
    quotes={};contracts={}
    if len(items)>MAX_VALUATIONS:
        rows=[]
        oversized=True
    else:
        rows=[_valuation(api,config,kind,row,first["currency"],observed,quotes,contracts) for kind,row in items]
        oversized=False
    final=capture_demo_exposure(api,config,clock=clock)
    end=clock();_utc(end)
    if not timedelta(0)<=end-observed<=timedelta(seconds=10) or policy_day(end)[0]!=day:
        raise ValueError("valuation observation window exceeded or policy day changed")
    if any(first[k]!=final[k] for k in ("account_id","currency","balance","positions","orders")):
        raise ValueError("broker inventory changed during risk valuation")
    if _day_deals(first,day_start)!=_day_deals(final,day_start):
        raise ValueError("policy-day deal inventory changed during risk valuation")
    for symbol,initial in quotes.items():
        current=api.symbol_info(symbol)
        if current is None or any(getattr(current,k,None)!=v for k,v in contracts[symbol].items()):
            raise ValueError("broker contract changed during risk valuation")
        if _tick(api,symbol,end)!=initial:
            raise ValueError("broker quote changed during risk valuation")
    account=verify_demo_scope(api,config)
    final_clock=clock();_utc(final_clock)
    if not timedelta(0)<=final_clock-end<=timedelta(seconds=5) or policy_day(final_clock)[0]!=day:
        raise ValueError("account valuation elapsed time changed")
    if _number(account.balance)!=final["balance"] or account.currency!=final["currency"]:
        raise ValueError("account changed during risk valuation")
    eq=_number(account.equity);free=_number(account.margin_free)
    margin_raw=getattr(account,"margin",None)
    margin=_number(margin_raw,minimum=0) if margin_raw is not None else None
    blockers=["broker_snapshot_not_atomic","verified_broker_risk_baseline_required",
              "complete_cost_gap_and_slippage_reserve_missing","actual_broker_reservations_uncommissioned",
              "broker_history_completeness_unverified"]
    if oversized:blockers.append("inventory_valuation_bound_exceeded")
    if margin is None:blockers.append("broker_margin_used_unavailable")
    elif abs(eq-(margin+free))>max(.01,abs(eq)*1e-6):
        blockers.append("broker_margin_identity_mismatch")
    if eq<=0 or free<0:blockers.append("nonpositive_equity_or_margin")
    daily=classify_deals(api,final,day_start)
    if daily["unknown_deals"] or daily["nontrade_deals"]:
        blockers.append("policy_day_cashflow_or_cost_classification_required")
    if any(r["blockers"] for r in rows):blockers.append("inventory_contains_unverified_risk_components")
    gross_stop=None if oversized else _sum_or_none(rows,"gross_stop_loss")
    gross_notional=None if oversized else _sum_or_none(rows,"gross_notional_account")
    pending_margin=None if oversized else _sum_or_none([r for r in rows if r["kind"]=="order"],"estimated_pending_margin")
    risk_fraction=gross_stop/eq if gross_stop is not None and eq>0 else None
    if risk_fraction is not None and not isfinite(risk_fraction):
        risk_fraction=None;blockers.append("gross_stop_fraction_overflow")
    if risk_fraction is not None and risk_fraction>=.015:blockers.append("gross_stop_loss_exceeds_paper_daily_ceiling")
    if gross_notional is not None and eq>0 and gross_notional>eq:blockers.append("gross_notional_exceeds_paper_leverage_ceiling")
    # Only a flat, observed near-boundary opening sample may seed a diagnostic
    # local-policy baseline. It is explicitly not authoritative broker equity.
    candidate=(0<= (end-day_start).total_seconds()<=5 and not items and
               not _day_deals(final,day_start) and eq==final["balance"] and margin==0 and free==eq)
    result={"schema":1,"mode":"READ_ONLY_DEMO_ACCOUNT_RISK","account_id":final["account_id"],
            "currency":final["currency"],"observed_at":_utc(end),"inventory_receipt_id":_digest(final),
            "policy_day":day,"policy_day_start_utc":_utc(day_start),"policy_timezone":str(RISK_ZONE),
            "balance":final["balance"],"equity":eq,"free_margin":free,"margin_used":margin,
            "position_count":len(final["positions"]),"order_count":len(final["orders"]),
            "valuations":rows,"quote_receipts":{k:list(v) for k,v in quotes.items()},"contract_receipts":contracts,"gross_stop_loss":gross_stop,"gross_stop_fraction":risk_fraction,
            "gross_notional_account":gross_notional,"estimated_pending_margin":pending_margin,
            "gross_values_include_costs":False,"day_deal_classification":daily,
            "opening_observation_candidate":candidate,"blockers":blockers,
            "broker_risk_ledger_reconciled":False,"execution_authorized":False}
    return final,result
