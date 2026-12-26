from dataclasses import replace
from datetime import datetime, timedelta, timezone
import unittest

from ict_smc_quant.contracts import MarketBar
from ict_smc_quant.research_pipeline import (
    PIPELINE_VERSION, run_research_cycle, validate_market_series,
)
from ict_smc_quant.scanner import ScannerConfig


def make_bars(closes):
    base = datetime(2025, 1, 1, tzinfo=timezone.utc)
    bars = []
    for index, close in enumerate(closes):
        stamp = base + timedelta(minutes=5 * index)
        bars.append(MarketBar(
            instrument="BTCUSDT", venue="BINANCE_FUTURES", timeframe="M5",
            timestamp=stamp, received_at=stamp + timedelta(minutes=5, seconds=1),
            open=close - 0.2, high=close + 0.5, low=close - 0.5,
            close=close, volume=100 + index, volume_type="exchange_traded",
        ))
    return bars


class DataQualityTests(unittest.TestCase):
    def test_valid_series_passes(self):
        report = validate_market_series(make_bars([100, 101, 102]))
        self.assertTrue(report.passed)
        self.assertEqual(report.bars_accepted, 3)

    def test_open_and_duplicate_bars_are_rejected(self):
        bars = make_bars([100, 101, 102])
        bars[1] = replace(bars[1], is_closed=False)
        bars[2] = replace(bars[2], timestamp=bars[1].timestamp)
        report = validate_market_series(bars)
        self.assertFalse(report.passed)
        self.assertIn("bar_not_closed", {x.code for x in report.issues})
        self.assertIn("duplicate_bar", {x.code for x in report.issues})


class ResearchCycleTests(unittest.TestCase):
    def test_cycle_integrates_scanner_forecasts_and_trace_events(self):
        bars = make_bars([100, 101, 100, 102, 101, 103, 102, 104])
        cfg = ScannerConfig(lookback=3, atr_period=2, minimum_evidence_score=0)
        issued = bars[-1].received_at + timedelta(seconds=1)
        cycle = run_research_cycle(bars, issued_at=issued, scanner_config=cfg)
        self.assertEqual(cycle.pipeline_version, PIPELINE_VERSION)
        self.assertEqual(cycle.status, "research_complete")
        serial_cycle = run_research_cycle(
            bars, issued_at=issued, scanner_config=cfg, dataset_serial="DS-20250101-000001"
        )
        self.assertEqual(serial_cycle.dataset_serial, "DS-20250101-000001")
        self.assertNotEqual(serial_cycle.cycle_id, cycle.cycle_id)
        self.assertEqual(len(cycle.forecasts), 2)
        self.assertTrue(all(e.source_digest for e in cycle.events))
        self.assertEqual(cycle.cycle_id, run_research_cycle(
            bars, issued_at=issued, scanner_config=cfg).cycle_id)

    def test_invalid_input_fails_before_analysis(self):
        bars = make_bars([100, 101, 102])
        bars[-1] = replace(bars[-1], is_closed=False)
        with self.assertRaisesRegex(ValueError, "quality gate"):
            run_research_cycle(bars)

    def test_issue_time_cannot_precede_latest_receipt(self):
        bars = make_bars([100, 101, 102])
        with self.assertRaisesRegex(ValueError, "precedes"):
            run_research_cycle(bars, issued_at=bars[-1].timestamp)


if __name__ == "__main__":
    unittest.main()
