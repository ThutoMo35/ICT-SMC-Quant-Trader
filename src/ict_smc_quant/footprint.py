"""Exchange trade-side footprint. Never infer bid/ask traded volume from OHLC or FX ticks."""
from dataclasses import dataclass
from datetime import datetime,timedelta,timezone
from decimal import Decimal,InvalidOperation
from collections import defaultdict
from .reversal_features import trade_flow_reversal

@dataclass(frozen=True)
class TradePrint:
    instrument:str
    venue:str
    trade_id:str
    timestamp:datetime
    received_at:datetime
    price:Decimal
    quantity:Decimal
    aggressor:str
    def __post_init__(self):
        if not all(isinstance(x,str) and x.strip() for x in (self.instrument,self.venue,self.trade_id)) or self.timestamp.utcoffset()!=timedelta(0) or self.received_at.utcoffset()!=timedelta(0) or self.received_at<self.timestamp:raise ValueError("invalid trade identity/time")
        if not isinstance(self.price,Decimal) or not isinstance(self.quantity,Decimal) or not self.price.is_finite() or not self.quantity.is_finite() or self.price<=0 or self.quantity<=0:raise ValueError("invalid trade price/quantity")
        if self.aggressor not in ("buy","sell","unknown"):raise ValueError("invalid aggressor side")

def binance_aggregate_prints(rows, *, instrument, received_at):
    result=[]
    for r in rows:
        if type(r["m"]) is not bool:raise ValueError("missing maker flag")
        t=datetime.fromtimestamp(int(r["T"])/1000,timezone.utc)
        result.append(TradePrint(instrument,"BINANCE_FUTURES_USDM",str(r["a"]),t,received_at,Decimal(r["p"]),Decimal(r["q"]),"sell" if r["m"] else "buy"))
    return result

def footprint(trades, *, start,end,as_of,bin_size:Decimal,window_complete=False,minimum_volume=Decimal("0.01")):
    """Explicit requested window and price bins. Diagonal ratio requires both observed levels.
    window_complete is a caller's provider-window receipt, not independently proven coverage.
    """
    if any(t.utcoffset()!=timedelta(0) for t in (start,end,as_of)) or not start<end<=as_of:raise ValueError("invalid window")
    if not isinstance(bin_size,Decimal) or not bin_size.is_finite() or bin_size<=0 or not minimum_volume.is_finite() or minimum_volume<=0:raise ValueError("invalid footprint grid")
    b=list(trades)
    if not b:return {"status":"unavailable","execution_authorized":False,"reversal_context":{"status":"unavailable","reason":"no_trades","absorption":None,"exhaustion":None,"execution_authorized":False}}
    if len({(x.instrument,x.venue) for x in b})!=1 or len({x.trade_id for x in b})!=len(b) or any(not start<=x.timestamp<end or x.received_at>as_of for x in b):raise ValueError("mixed, duplicate or unavailable trade")
    bins=defaultdict(lambda:{"buy":Decimal(0),"sell":Decimal(0),"unknown":Decimal(0),"prints":0})
    for t in b:
        index=int(t.price//bin_size)
        bins[index][t.aggressor]+=t.quantity;bins[index]["prints"]+=1
    rows=[]
    for i,d in sorted(bins.items()):
        below=bins.get(i-1);above=bins.get(i+1)
        buy_imb=bool(below and d["buy"]>=minimum_volume and below["sell"]>=minimum_volume and d["buy"]>=3*below["sell"])
        sell_imb=bool(above and d["sell"]>=minimum_volume and above["buy"]>=minimum_volume and d["sell"]>=3*above["buy"])
        rows.append(dict(price=str(i*bin_size),buy=str(d["buy"]),sell=str(d["sell"]),unknown=str(d["unknown"]),
                         delta=str(d["buy"]-d["sell"]),total=str(d["buy"]+d["sell"]+d["unknown"]),prints=d["prints"],
                         diagonal_buy_imbalance=buy_imb,diagonal_sell_imbalance=sell_imb))
    totals={s:sum((d[s] for d in bins.values()),Decimal(0)) for s in ("buy","sell","unknown")}
    total=sum(totals.values());delta=totals["buy"]-totals["sell"]
    reversal=trade_flow_reversal(b,start=start,end=end,bin_size=bin_size,minimum_volume=minimum_volume,
        observed_window=window_complete is True and totals["unknown"]==0)
    return dict(instrument=b[0].instrument,venue=b[0].venue,start=start.isoformat(),end=end.isoformat(),as_of=as_of.isoformat(),
        prints=len(b),bin_size=str(bin_size),totals={k:str(v) for k,v in totals.items()},total_volume=str(total),delta=str(delta),
        delta_ratio=float(delta/total) if total else None,poc_price=str(max(sorted(bins),key=lambda i:sum(bins[i][s] for s in totals))*bin_size),
        window_complete=window_complete is True,coverage_independently_verified=False,status="observed_window" if window_complete is True and totals["unknown"]==0 else "partial_or_unknown_side",
        levels=rows,reversal_context=reversal,execution_authorized=False)
