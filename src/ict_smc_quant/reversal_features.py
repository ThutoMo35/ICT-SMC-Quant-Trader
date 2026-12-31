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


def trade_flow_reversal(trades, *, start, end, bin_size, minimum_volume, observed_window):
    """Two equal-duration, closed trade windows; uncalibrated advisory proxies.

    Called only after footprint identity, receipt time and coverage checks.
    A price bin is not necessarily an exchange tick. Passive queue
    replenishment cannot be established from trades alone.
    """
    from decimal import Decimal

    context = dict(status="unavailable", absorption=None, exhaustion=None,
                   passive_replenishment_verified=False,
                   independent_vote=False, execution_authorized=False)
    if observed_window is not True:
        return dict(context, reason="incomplete_or_unknown_aggressor")
    midpoint = start + (end-start)/2
    halves = ([p for p in trades if p.timestamp < midpoint],
              [p for p in trades if p.timestamp >= midpoint])

    def stats(prints):
        if len(prints) < 3:
            return None
        ordered = sorted(prints, key=lambda p: p.timestamp)
        # If same-time prints have different prices, first/last prices
        # cannot be unambiguously determined without a venue sequence.
        for bound in (ordered[0].timestamp, ordered[-1].timestamp):
            if len({p.price for p in ordered if p.timestamp == bound}) != 1:
                return None
        if ordered[0].timestamp == ordered[-1].timestamp:
            return None
        buy=sum((p.quantity for p in ordered if p.aggressor=="buy"),Decimal(0))
        sell=sum((p.quantity for p in ordered if p.aggressor=="sell"),Decimal(0))
        return dict(buy=buy,sell=sell,delta=buy-sell,total=buy+sell,
                    first=ordered[0].price,last=ordered[-1].price,
                    high=max(p.price for p in ordered),low=min(p.price for p in ordered))

    prior,latest=map(stats,halves)
    if prior is None or latest is None:
        return dict(context, reason="insufficient_or_ambiguous_trade_sequence")
    context["status"]="observed_proxy"
    context["calibrated"]=False
    context["policy"]={"version":"two_half_window_v1","minimum_prints_per_half":3,
                       "minimum_volume":str(minimum_volume),"bin_size":str(bin_size),
                       "minimum_prior_move_bins":2,"maximum_stall_bins":1,
                       "minimum_prior_delta_ratio":0.6,"maximum_exhaustion_delta_ratio":0.5}
    if prior["total"] < minimum_volume or latest["total"] < minimum_volume:
        return context
    sign=1 if prior["delta"]>0 else -1
    if (abs(prior["delta"])/prior["total"] < Decimal("0.6")
            or sign*(prior["last"]-prior["first"]) < 2*bin_size):
        return context
    extreme=prior["high"] if sign>0 else prior["low"]
    if (abs(latest["first"]-extreme)>bin_size
            or abs(latest["last"]-extreme)>bin_size
            or latest["high"]-latest["low"]>bin_size
            or sign*latest["delta"]<=0):
        return context
    side="buy" if sign>0 else "sell"
    common=dict(aggressor_side=side, reference_extreme=str(extreme),
                price_change_bins=str((latest["last"]-latest["first"])/bin_size),
                prior_signed_volume=str(prior["delta"]),signed_volume=str(latest["delta"]),
                candidate_only=True)
    # Strong continued aggressive pressure with little progress.
    # Reuse the existing absorption predicate; its legacy side label
    # refers to aggression, not a proven passive buyer/seller.
    if latest["total"]>=prior["total"]:
        candidate=absorption(latest["buy"],latest["sell"],
                             (latest["last"]-latest["first"])/bin_size,
                             minimum_volume)
        if candidate:
            context["absorption"]=dict(common, delta_ratio=float(candidate["delta_ratio"]),
                                        total_volume=str(candidate["volume"]))
    # Exhaustion: lower participation and pressure in the same direction.
    if (abs(latest["delta"])<=abs(prior["delta"])/2
            and latest["total"]<=prior["total"]/2):
        context["exhaustion"]=dict(common,signed_volume_ratio=float(abs(latest["delta"]/prior["delta"])))
    return context
