"""Research-only chart primitives. Input timestamps are bar opens in UTC."""
from datetime import timedelta, timezone
from hashlib import sha256
from zoneinfo import ZoneInfo
from .scanner import scan_bars

def map_overlays(bars, minutes=15, window=15, zone="UTC", hour=14, minute=0):
    if minutes<=0 or window<=0 or window%minutes:
        raise ValueError("opening window must align with source bars")
    bars=list(bars)
    candidates=scan_bars(bars)
    step=timedelta(minutes=minutes)
    tz=ZoneInfo(zone)
    out=[]; ranges={}; seen=set()
    receipt={};latest=None
    for b in bars:
        latest=max(b.received_at,latest) if latest is not None else b.received_at
        receipt[b.timestamp]=latest
    def emit(b,kind,lo,hi,aliases=(),source=None):
        available=max(b.timestamp+step,receipt[b.timestamp])
        raw=f"{b.instrument}|{b.venue}|{b.timeframe}|{available.isoformat()}|{kind}|{lo}|{hi}"
        key=sha256(raw.encode()).hexdigest()[:24]
        if key in seen: return
        seen.add(key)
        out.append(dict(id=key,kind=kind,low=lo,high=hi,mid=(lo+hi)/2,
            available_at=available.isoformat(),instrument=b.instrument,venue=b.venue,
            timeframe=b.timeframe,aliases=list(aliases),source=source,version="overlay-v1"))
    for i,b in enumerate(bars):
        local=b.timestamp.astimezone(tz)
        start=local.replace(hour=hour,minute=minute,second=0,microsecond=0).astimezone(timezone.utc)
        end=start+timedelta(minutes=window)
        if start<=b.timestamp<end:
            ranges.setdefault(start,[]).append(b)
        if start in ranges:
            r=ranges[start]
            complete=len(r)==window//minutes and all(x.timestamp==start+j*step for j,x in enumerate(r))
            if complete:
                lo=min(x.low for x in r); hi=max(x.high for x in r)
                if b.timestamp+step==end: emit(b,"opening_range",lo,hi,("ORB","AMD_range"))
                elif b.timestamp>=end and i:
                    prev=bars[i-1]
                    if b.close>hi and prev.close<=hi: emit(b,"orb_break_up",hi,hi,("ORB",))
                    if b.close<lo and prev.close>=lo: emit(b,"orb_break_down",lo,lo,("ORB",))
                    up=b.high>hi and lo<=b.close<=hi
                    down=b.low<lo and lo<=b.close<=hi
                    if up and down: emit(b,"ambiguous_double_sweep",lo,hi,("ORB","AMD"))
                    elif up: emit(b,"range_sweep_high",hi,b.high,("ORB_fade","Turtle_Soup_proxy","AMD_sweep"))
                    elif down: emit(b,"range_sweep_low",b.low,lo,("ORB_fade","Turtle_Soup_proxy","AMD_sweep"))
        if i and bars[i-1].timestamp+step==b.timestamp:
            p=bars[i-1]
            up=b.high>p.high and p.low<=b.close<=p.high
            down=b.low<p.low and p.low<=b.close<=p.high
            if up or down:
                emit(b,"crt_double_sweep" if up and down else "crt_sweep_high" if up else "crt_sweep_low",p.low,p.high,("CRT","range_reclaim"))
    lookup={b.timestamp:b for b in bars}
    for c in candidates:
        b=lookup[c.detected_at]
        lo=c.entry_zone_low if c.entry_zone_low is not None else c.reference_level
        hi=c.entry_zone_high if c.entry_zone_high is not None else c.reference_level
        emit(b,c.setup_type,min(lo,hi),max(lo,hi),("ICT","SMC"),c.setup_id)
    return sorted(out,key=lambda e:(e["available_at"],e["id"]))
