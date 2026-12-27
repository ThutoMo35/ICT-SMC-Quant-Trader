"""End-to-end regressions for the Binance historical-data / research-cycle seam."""
from datetime import datetime, timedelta, timezone

import pytest

from ict_smc_quant.binance_research import run_binance_usdm_research
from ict_smc_quant.scanner import ScannerConfig


UTC = timezone.utc


def rows(n=15, missing=()):
    data = []
    for i in range(n):
        if i in missing:
            continue
        open_ms = i * 900_000
        price = 100.0 + i * 0.25
        data.append([
            open_ms, str(price), str(price + 1), str(price - 1),
            str(price + .1), "25", open_ms + 899_999,
            "2500", 10, "11", "1100", "0",
        ])
    return data


def run(data, *, issued=None, retrieved=None, strict=True):
    return run_binance_usdm_research(
        data,
        symbol="BTCUSDT",
        interval="15m",
        retrieved_at=retrieved or datetime(1970, 1, 1, 5, tzinfo=UTC),
        issued_at=issued or datetime(1970, 1, 1, 5, tzinfo=UTC),
        require_contiguous=strict,
        scanner_config=ScannerConfig(lookback=3, atr_period=2, minimum_evidence_score=0),
    )


def test_canonical_ingestion_reaches_research_and_preserves_provenance():
    result = run(rows())
    assert len(result.history.bars) == 15
    assert result.history.quality.contiguous
    assert result.history.availability_timestamps_assumed
    assert result.research.data_quality.passed
    assert result.research.status == "research_complete"
    assert result.research.dataset_serial == "binance-usdm:" + result.history.content_sha256
    assert result.research.forecasts
    assert any(e.event_type == "quantitative_features" for e in result.research.events)
    assert result.research.cycle_id == run(rows()).research.cycle_id


def test_gap_rejected_before_research():
    with pytest.raises(ValueError, match="not contiguous"):
        run(rows(missing=(4,)))


def test_future_bar_is_rejected_by_issued_at_gate():
    with pytest.raises(ValueError, match="precedes"):
        run(rows(), issued=datetime(1970, 1, 1, 0, 10, tzinfo=UTC))


def test_incomplete_latest_bar_excluded():
    retrieved = datetime(1970, 1, 1, 3, 31, tzinfo=UTC)
    result = run(rows(), retrieved=retrieved, issued=retrieved)
    assert len(result.history.bars) == 14
    assert result.history.quality.excluded_unavailable_rows == 1
