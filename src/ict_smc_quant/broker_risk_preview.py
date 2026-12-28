"""Read-only broker contract valuation; not a trade or order authorization."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from math import isfinite

from .demo_ledger import _number, _text, _utc, verify_demo_scope
from .telemetry import stable_account_id

MAX_QUOTE_AGE = 5


def _positive(x):
    v=_number(x,minimum=0)
    if v<=0: raise ValueError("positive value required")
    return v


def _grid(value, step):
    try:
        return Decimal(str(value)) % Decimal(str(step)) == 0
    except InvalidOperation:
        return False


def _tick(api, symbol, now):
    tick=api.symbol_info_tick(symbol)
    if tick is None or type(getattr(tick,"time_msc",None)) is not int or tick.time_msc<=0:
        raise ValueError("broker quote unavailable")
    age=(now-datetime.fromtimestamp(tick.time_msc/1000,timezone.utc)).total_seconds()
    if not 0<=age<=MAX_QUOTE_AGE:
        raise ValueError("broker quote stale or future")
    bid,ask=_positive(tick.bid),_positive(tick.ask)
    if ask<bid:
        raise ValueError("invalid broker spread")
    return tick.time_msc,bid,ask


def preview(api, config, *, symbol, side, volume, stop, target,
            clock=lambda:datetime.now(timezone.utc)):
    """Hypothetical current-quote estimates in the paired demo account currency.

    MT5 order_calc_profit and order_calc_margin are valuation functions; they do
    not check or send an order. Costs, gap risk, pending/open margin offsets and
    historical equity baselines are not established by these calculations.
    """
    _text(symbol)
    if symbol.strip()!=symbol or side not in ("buy","sell"):
        raise ValueError("exact symbol and buy/sell side required")
    volume,stop,target=map(_positive,(volume,stop,target))
    before=verify_demo_scope(api,config)
    balance,currency=_number(before.balance),_text(before.currency)
    info=api.symbol_info(symbol)
    if info is None or info.name!=symbol:
        raise ValueError("exact broker contract unavailable")
    allowed=[getattr(api,"SYMBOL_TRADE_MODE_FULL",None),
             getattr(api,"SYMBOL_TRADE_MODE_LONGONLY" if side=="buy" else "SYMBOL_TRADE_MODE_SHORTONLY",None)]
    if type(info.trade_mode) is not int or info.trade_mode not in [v for v in allowed if type(v) is int]:
        raise ValueError("broker contract does not permit requested side")
    vmin,vmax,step=map(_positive,(info.volume_min,info.volume_max,info.volume_step))
    if not vmin<=volume<=vmax or not _grid(volume,step):
        raise ValueError("volume outside broker limits or not aligned to step")
    price_step,point=map(_positive,(info.trade_tick_size,info.point))
    stops_level=_number(info.trade_stops_level,minimum=0)
    if not all(_grid(x,price_step) for x in (stop,target)):
        raise ValueError("protective prices not aligned to tick size")
    now=clock();_utc(now)
    stamp,bid,ask=_tick(api,symbol,now)
    entry=ask if side=="buy" else bid
    if not _grid(entry,price_step):
        raise ValueError("broker quote not aligned to contract tick size")
    # Stop on the correct side of the executable liquidation quote. Target
    # must also be beyond the entry and comply with reported minimum distance.
    distance=Decimal(str(stops_level))*Decimal(str(point))
    b,a,st,tp,e=map(lambda v:Decimal(str(v)),(bid,ask,stop,target,entry))
    if side=="buy":
        protective=st<b and tp>e and b-st>=distance and tp-b>=distance
    else:
        protective=st>a and tp<e and st-a>=distance and a-tp>=distance
    if not protective:
        raise ValueError("invalid stop/target direction or minimum distance")
    action=getattr(api,"ORDER_TYPE_BUY" if side=="buy" else "ORDER_TYPE_SELL",None)
    if type(action) is not int:
        raise ValueError("broker operation constant unavailable")
    verify_demo_scope(api,config)
    loss=_number(api.order_calc_profit(action,symbol,volume,entry,stop))
    verify_demo_scope(api,config)
    reward=_number(api.order_calc_profit(action,symbol,volume,entry,target))
    verify_demo_scope(api,config)
    margin=_positive(api.order_calc_margin(action,symbol,volume,entry))
    after=verify_demo_scope(api,config)
    if loss>=0 or reward<=0:
        raise ValueError("broker valuation inconsistent with protective direction")
    if currency!=after.currency or balance!=_number(after.balance):
        raise ValueError("broker account changed during valuation")
    end=clock();_utc(end)
    if not timedelta(0)<=end-now<=timedelta(seconds=5) or _tick(api,symbol,end)!=(stamp,bid,ask):
        raise ValueError("broker quote changed during valuation")
    final=verify_demo_scope(api,config)
    current_info=api.symbol_info(symbol)
    fields=("name","trade_mode","volume_min","volume_max","volume_step","trade_tick_size","point","trade_stops_level","trade_calc_mode","trade_contract_size","currency_profit")
    if (current_info is None or any(getattr(current_info,k,None)!=getattr(info,k,None) for k in fields)):
        raise ValueError("broker contract changed during valuation")
    final=verify_demo_scope(api,config)
    if currency!=final.currency or balance!=_number(final.balance):
        raise ValueError("broker account changed during valuation")
    equity=_positive(final.equity);free=_number(final.margin_free,minimum=0)
    # Gross notional is only reportable for straightforward linear FX with
    # matching profit/account currency; never invent conversions for other markets.
    calc=getattr(api,"SYMBOL_CALC_MODE_FOREX",None)
    nolev=getattr(api,"SYMBOL_CALC_MODE_FOREX_NO_LEVERAGE",None)
    notional=None
    if (getattr(info,"currency_profit",None)==currency and
            getattr(info,"trade_calc_mode",None) in [x for x in (calc,nolev) if type(x) is int]):
        notional=_positive(entry*volume*_positive(info.trade_contract_size))
    fraction=_number(-loss/equity,minimum=0)
    rr=_positive(reward/-loss)
    blockers=["verified_account_baseline_required","open_exposure_and_reservations_not_reconciled",
              "commission_swap_gap_and_slippage_not_valued","demo_order_lifecycle_not_commissioned"]
    if notional is None:blockers.append("account_currency_notional_unverified")
    if fraction>.005:blockers.append("gross_stop_loss_exceeds_paper_trade_ceiling")
    if margin>free:blockers.append("estimated_margin_exceeds_free_margin")
    return {"mode":"READ_ONLY_DEMO_VALUATION","account_id":stable_account_id("mt5",after.server,str(after.login)),
            "symbol":symbol,"side":side,"volume":volume,"currency":currency,"quote_time_ms":stamp,
            "observed_at":_utc(end),"bid":bid,"ask":ask,"entry":entry,"stop":stop,"target":target,
            "spread":ask-bid,"gross_stop_loss":-loss,"gross_target_reward":reward,"gross_reward_risk":rr,
            "gross_stop_fraction":fraction,"estimated_margin":margin,"free_margin":free,
            "gross_notional_account":notional,"equity_observed":equity,"contract_receipt":{k:getattr(current_info,k,None) for k in fields},"blockers":blockers,
            "costs_included":False,"broker_risk_authorized":False,"execution_authorized":False}
