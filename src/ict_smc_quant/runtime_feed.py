"""Transport-independent paper runtime feed; never sends broker orders."""
from datetime import timedelta
from math import isfinite
from threading import RLock
from .contracts import MarketBar
from .order_simulation import Quote
from .unified_runtime import UnifiedRuntime

class RuntimeFeed:
    def __init__(self, runtime: UnifiedRuntime):
        self.runtime = runtime
        self.lock = RLock()
        self.last_event = None

    def closed_bars(self, adapter, bars, *, now, **decision):
        bars = tuple(bars)
        if not bars:
            raise ValueError("Missing bars")
        with self.lock:
            self._clock(now)
            for b in bars:
                if not isinstance(b, MarketBar) or b.timeframe.lower() not in ("15m","m15"):
                    raise ValueError("Expected canonical 15-minute bars")
                if not b.is_closed or b.timestamp + timedelta(minutes=15) > b.received_at or b.received_at > now:
                    raise ValueError("Unclosed or unavailable bar")
                if not all(isfinite(x) and x > 0 for x in (b.open,b.high,b.low,b.close)):
                    raise ValueError("Invalid OHLC")
                if b.high < max(b.open,b.close,b.low) or b.low > min(b.open,b.close):
                    raise ValueError("Invalid OHLC bounds")
            result = self.runtime.cycle(adapter,bars,now=now,**decision)
            self.last_event = now
            return result

    def quote(self, quote: Quote, *, instrument: str, venue: str):
        with self.lock:
            if (instrument, venue) != (self.runtime.instrument, self.runtime.venue):
                raise ValueError("Quote series identity mismatch")
            self._clock(quote.at)
            if not all(isfinite(x) and x > 0 for x in (quote.bid,quote.ask)) or quote.ask < quote.bid:
                raise ValueError("Invalid bid/ask")
            result = self.runtime.on_quote(quote, instrument=instrument, venue=venue)
            self.last_event = quote.at
            return result

    def _clock(self, at):
        if at.utcoffset() != timedelta(0) or (self.last_event is not None and at < self.last_event):
            raise ValueError("Nonmonotonic UTC feed")
