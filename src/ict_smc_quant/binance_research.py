"""Connect public Binance USD-M klines to the existing verified research pipeline.

Read-only, deterministic processing of *supplied* API payloads; the network transport
remains outside this module. No account access, credentials, voting or order placement.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from .historical_data import HistoricalBarBatch, parse_binance_usdm_klines
from .research_pipeline import ResearchCycle, run_research_cycle
from .scanner import ScannerConfig


@dataclass(frozen=True, slots=True)
class BinanceResearchResult:
    history: HistoricalBarBatch
    research: ResearchCycle


def run_binance_usdm_research(
    raw_klines,
    *,
    symbol: str,
    interval: str,
    retrieved_at: datetime,
    issued_at: datetime,
    dataset_serial: str | None = None,
    availability_delay_ms: int = 1000,
    require_contiguous: bool = True,
    horizon_bars: int = 1,
    scanner_config: ScannerConfig | None = None,
) -> BinanceResearchResult:
    """Fail closed on incomplete data and join canonical historical and research contracts.

    The Binance REST transport is responsible for obtaining the original 12-field
    klines; this function never asserts that synthetic receipt times were observed.
    The research decision time must not precede any assumed bar availability.
    """
    history = parse_binance_usdm_klines(
        raw_klines,
        symbol=symbol,
        interval=interval,
        retrieved_at=retrieved_at,
        availability_delay_ms=availability_delay_ms,
        require_contiguous=require_contiguous,
    )
    research = run_research_cycle(
        history.bars,
        issued_at=issued_at,
        horizon_bars=horizon_bars,
        scanner_config=scanner_config,
        dataset_serial=dataset_serial or f"binance-usdm:{history.content_sha256}",
    )
    return BinanceResearchResult(history=history, research=research)
