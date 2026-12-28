"""Closed M15 price-action hypotheses. No order or sizing authority."""
from datetime import timedelta
from math import isfinite

STEP = timedelta(minutes=15)


def zone_snapshot(bars, *, as_of, cost_bps=0):
    """Use the latest 96 bars plus formation history. Availability includes receipt lag."""
    b = list(bars)[-112:]
    if (not b or as_of.utcoffset() is None or not isfinite(cost_bps) or cost_bps < 0):
        raise ValueError("invalid snapshot")
    key = (b[0].instrument, b[0].venue, b[0].timeframe)
    if key[2].lower() not in ("m15", "15m"):
        raise ValueError("expected M15")
    received = []
    for i, x in enumerate(b):
        if ((x.instrument, x.venue, x.timeframe) != key or not x.is_closed
                or x.timestamp + STEP > as_of or x.received_at > as_of
                or (i and x.timestamp != b[i-1].timestamp + STEP)
                or not 0 < x.low <= min(x.open, x.close) <= max(x.open, x.close) <= x.high
                or not all(isfinite(p) for p in (x.open, x.close, x.high, x.low))):
            raise ValueError("invalid, unavailable or discontinuous series")
        received.append(max(x.timestamp + STEP, x.received_at))
    zones = []
    price = b[-1].close
    stale = as_of >= b[-1].timestamp + 2*STEP
    for i in range(16, len(b)):
        base, move = b[i-1], b[i]
        prior = b[i-15:i-1]
        atr = sum(max(x.high, b[k-1].close) - min(x.low, b[k-1].close)
                  for k, x in enumerate(prior, i-15)) / 14
        width = base.high - base.low
        body = abs(move.close - move.open)
        if (not 0 < width <= atr or body < 1.25*atr
                or not base.low <= move.open <= base.high):
            continue
        demand = move.close > move.open
        if demand:
            boundary = max(x.high for x in b[i-6:i])
            if move.close <= boundary or base.close > base.open:
                continue
        else:
            boundary = min(x.low for x in b[i-6:i])
            if move.close >= boundary or base.close < base.open:
                continue
        lo, hi = base.low, base.high
        state, visits, inside, stop = "fresh", 0, False, len(b)-1
        for j in range(i+1, len(b)):
            x = b[j]
            if (x.close < lo if demand else x.close > hi):
                state, stop = "broken", j
                break
            if j-i >= 64:
                state, stop = "expired", j
                break
            overlap = x.high >= lo and x.low <= hi
            if overlap and not inside:
                visits += 1
            if overlap:
                away = x.close > hi if demand else x.close < lo
                state = "rejected" if away else "testing"
            inside = overlap
        known = max(received[i-16:i+1])
        valid = state not in ("expired", "broken") and not stale
        gap = max(lo-price, price-hi, 0)
        # Distance from the last close to a potential obstacle, never a return estimate.
        ahead = price > hi if demand else price < lo
        room = 10000 * gap/price - cost_bps if valid and ahead else None
        volume_ratio = None
        if all(x.volume_type == "exchange_traded" and x.volume > 0 for x in prior+[move]):
            volume_ratio = move.volume / (sum(x.volume for x in prior)/14)
        zones.append(dict(kind="demand" if demand else "supply", low=lo, high=hi,
                          base_at=base.timestamp.isoformat(), available_at=known.isoformat(),
                          confirmed=i, end=stop, status=state, valid=valid, visits=visits,
                          break_level=boundary, displacement_atr=round(body/atr, 3),
                          volume_ratio=volume_ratio, distance_bps=gap/price*10000,
                          room_after_cost_bps=room,
                          status_as_of=max(received[:stop+1]).isoformat()))
    return dict(schema="sd-m15-v1", instrument=key[0], venue=key[1], as_of=as_of.isoformat(),
                stale=stale, cost_bps=cost_bps, execution_authorized=False,
                candles=[[x.timestamp.isoformat(), x.open, x.high, x.low, x.close] for x in b],
                zones=zones)
