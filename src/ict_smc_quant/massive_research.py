"""Read-only Massive forex aggregate adapter; reuse canonical research cycle."""
from datetime import datetime, timedelta, timezone
from math import isfinite
from .contracts import MarketBar
from .data_pipeline import timeframe_seconds
from .research_pipeline import run_research_cycle

def massive_forex_bars(rows, *, ticker, timeframe, start, end, retrieved_at):
    """Normalize supplied aggregate rows; end is exclusive, all times UTC.
    Historical availability is conservatively set to actual retrieval time.
    No implied historical receipt, executable quote or traded volume.
    """
    for stamp in (start, end, retrieved_at):
        if stamp.tzinfo is None or stamp.utcoffset() != timedelta(0):
            raise ValueError("UTC required")
    if not ticker.startswith("C:") or start >= end:
        raise ValueError("invalid forex request")
    duration = timedelta(seconds=timeframe_seconds(timeframe))
    bars = []
    for row in rows:
        t = row["t"]
        if isinstance(t, bool) or not isinstance(t, int):
            raise ValueError("integer epoch milliseconds required")
        stamp = datetime(1970, 1, 1, tzinfo=timezone.utc) + timedelta(milliseconds=t)
        if not start <= stamp < end or stamp + duration > retrieved_at:
            raise ValueError("out-of-range or incomplete aggregate")
        if bars and stamp <= bars[-1].timestamp:
            raise ValueError("duplicate or unordered aggregate")
        o,h,l,c,v = (float(row[k]) for k in ("o","h","l","c","v"))
        if not all(isfinite(x) for x in (o,h,l,c,v)) or min(o,h,l,c)<=0:
            raise ValueError("invalid aggregate")
        bars.append(MarketBar(instrument=ticker, venue="MASSIVE_FOREX",
            timeframe=timeframe, timestamp=stamp, received_at=retrieved_at,
            open=o, high=h, low=l, close=c, volume=v, volume_type="unknown",
            source_id=f"massive:forex:{ticker}:{timeframe}:{t}"))
    if not bars:
        raise ValueError("empty aggregate response")
    return tuple(bars)

def run_massive_forex_research(rows, *, ticker, timeframe, start, end, retrieved_at, issued_at):
    bars = massive_forex_bars(rows, ticker=ticker, timeframe=timeframe,
        start=start, end=end, retrieved_at=retrieved_at)
    return run_research_cycle(bars, issued_at=issued_at)
