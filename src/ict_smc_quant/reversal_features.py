"""Research-only features; no execution authority. Inputs are completed OHLC bars."""
from math import log10, isfinite

def features(bars):
    b = list(bars)
    if not b:
        return {}
    for x in b:
        if not all(isfinite(v) for v in (x.open,x.high,x.low,x.close)) or not (0 < x.low <= min(x.open,x.close) <= max(x.open,x.close) <= x.high):
            raise ValueError("invalid OHLC")
    out = {}
    ha_open = (b[0].open+b[0].close)/2
    ha_close = (b[0].open+b[0].high+b[0].low+b[0].close)/4
    for x in b[1:]:
        ha_open = (ha_open+ha_close)/2
        ha_close = (x.open+x.high+x.low+x.close)/4
    out["heikin_ashi"] = dict(open=ha_open,close=ha_close,high=max(b[-1].high,ha_open,ha_close),low=min(b[-1].low,ha_open,ha_close))
    def mid(n, end=None):
        a = b[:end] if end is not None else b
        if len(a)<n: return None
        return (max(x.high for x in a[-n:])+min(x.low for x in a[-n:]))/2
    t,k=mid(9),mid(26)
    out["ichimoku"] = dict(tenkan=t,kijun=k,span_a_projected=(t+k)/2 if k is not None else None,span_b_projected=mid(52),cloud_a_current=(mid(9,-26)+mid(26,-26))/2 if len(b)>=52 else None,cloud_b_current=mid(52,-26),displacement=26)
    if len(b)>=15:
        tr=sum(max(x.high-x.low,abs(x.high-y.close),abs(x.low-y.close)) for y,x in zip(b[-15:-1],b[-14:]))
        width=max(x.high for x in b[-14:])-min(x.low for x in b[-14:])
        out["choppiness_14"]=100*log10(tr/width)/log10(14) if width>0 and tr>0 else None
        changes=[x.close-y.close for y,x in zip(b[:-1],b[1:])]
        g=sum(max(v,0) for v in changes[:14])/14
        l=sum(max(-v,0) for v in changes[:14])/14
        for v in changes[14:]:
            g=(13*g+max(v,0))/14
            l=(13*l+max(-v,0))/14
        rsi=100*g/(g+l) if g+l else 50
        out.update(rsi_14=rsi,oversold=rsi<30,overbought=rsi>70)
    if len(b)>=21:
        hi=max(x.high for x in b[-21:-1]); lo=min(x.low for x in b[-21:-1]); x=b[-1]
        out["bullish_reclaim"]=x.low<lo<x.close
        out["bearish_reclaim"]=x.high>hi>x.close
    return out

def absorption(aggressive_buy, aggressive_sell, price_change_ticks, min_volume, max_move_ticks=1):
    """Venue-local trade-side proxy, not proof of passive replenishment."""
    vals=(aggressive_buy,aggressive_sell,price_change_ticks,min_volume,max_move_ticks)
    if not all(isfinite(v) for v in vals) or min(aggressive_buy,aggressive_sell,max_move_ticks)<0 or min_volume<=0:
        raise ValueError("invalid absorption inputs")
    total=aggressive_buy+aggressive_sell
    if total<min_volume or abs(price_change_ticks)>max_move_ticks:
        return None
    delta=(aggressive_buy-aggressive_sell)/total
    if abs(delta)<0.6: return None
    return dict(side="potential_sell_absorption" if delta<0 else "potential_buy_absorption",volume=total,delta_ratio=delta,confidence="proxy")
