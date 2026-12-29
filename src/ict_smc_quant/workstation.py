"""Bounded read-only workstation evidence; never an order or quote route."""
from datetime import datetime, timezone
from functools import lru_cache
import os
from pathlib import Path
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
            "source_type":"bundled_historical","venue":"Binance USDT-M","time_basis":"UTC","volume_type":"TRADED_BASE_VOLUME",
            "digest":batch.content_sha256,"total_rows":len(batch.bars),"live":False,
            "execution_authorized":False,"premium_discount":pd,"pd_as_of":bars[-1].received_at.isoformat(),"bars":[{"timestamp":b.timestamp.isoformat(),
            "open":b.open,"high":b.high,"low":b.low,"close":b.close,"volume":b.volume}
            for b in bars]}

def native_chart(symbol, timeframe):
    from .native_mt5_probe import common_directory
    from .native_market_snapshot import archived_chart
    override=os.environ.get("ICTSMC_NATIVE_COMMON_DIR")
    if not override and os.name!="nt":raise FileNotFoundError("native archive not configured")
    common=Path(override) if override else common_directory()
    if not common.is_absolute():raise ValueError("invalid archive location")
    return archived_chart(common,symbol=symbol,tf=timeframe)

def synthetic_monte_carlo():
    diagnostic = run()
    sample = [ClosedTrade(t["pnl"]) for t in diagnostic["trades"] if "pnl" in t]
    equity, barrier, horizon, paths, seed = 10000, 9500, 100, 2000, 17
    return {"synthetic":True,"execution_authorized":False,"sample_size":len(sample),
            "starting_equity":equity,"barrier_equity":barrier,"horizon_trades":horizon,
            "simulations":paths,"seed":seed,"barrier_crossing_probability":
                probability_of_ruin(sample,equity,barrier,horizon,paths,seed),
            "limitation":"Synthetic ten-trade IID bootstrap; demonstration only, not empirical risk or a forecast."}
