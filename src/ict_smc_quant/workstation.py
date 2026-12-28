"""Bounded read-only workstation evidence; never an order or quote route."""
from datetime import datetime, timezone
from functools import lru_cache
from .replay import _bundled_rows, parse_binance_usdm_klines
from .execution_diagnostic import run
from .risk_metrics import ClosedTrade, probability_of_ruin

@lru_cache(maxsize=1)
def historical_chart():
    batch = parse_binance_usdm_klines(_bundled_rows(), symbol="BTCUSDT", interval="15m",
        retrieved_at=datetime(2026,12,26,0,0,2,tzinfo=timezone.utc), require_contiguous=True)
    bars = batch.bars[-192:]
    from .structure_context import structure
    pd=structure(bars,as_of=bars[-1].received_at).get("premium_discount",{})
    return {"symbol":"BTCUSDT","timeframe":"M15","source":"Bundled historical Binance USDT-M fixture",
            "digest":batch.content_sha256,"total_rows":len(batch.bars),"live":False,
            "execution_authorized":False,"premium_discount":pd,"pd_as_of":bars[-1].received_at.isoformat(),"bars":[{"timestamp":b.timestamp.isoformat(),
            "open":b.open,"high":b.high,"low":b.low,"close":b.close,"volume":b.volume}
            for b in bars]}

def synthetic_monte_carlo():
    diagnostic = run()
    sample = [ClosedTrade(t["pnl"]) for t in diagnostic["trades"] if "pnl" in t]
    equity, barrier, horizon, paths, seed = 10000, 9500, 100, 2000, 17
    return {"synthetic":True,"execution_authorized":False,"sample_size":len(sample),
            "starting_equity":equity,"barrier_equity":barrier,"horizon_trades":horizon,
            "simulations":paths,"seed":seed,"barrier_crossing_probability":
                probability_of_ruin(sample,equity,barrier,horizon,paths,seed),
            "limitation":"Synthetic ten-trade IID bootstrap; demonstration only, not empirical risk or a forecast."}
