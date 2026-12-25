from datetime import datetime, timedelta, timezone
from dataclasses import replace
import unittest

from ict_smc_quant.contracts import MarketBar
from ict_smc_quant.forecast import forecast_baselines
from ict_smc_quant.replay import replay_history
from ict_smc_quant.scanner import ScannerConfig, scan_bars

UTC = timezone.utc
BASE = datetime(2025, 1, 1, tzinfo=UTC)


def make_bars(closes, instrument="BTCUSDT", venue="BINANCE_FUTURES",
              timeframe="M5", volume_type="exchange_traded"):
    result = []
    for i, close in enumerate(closes):
        ts = BASE + timedelta(minutes=5 * i)
        result.append(MarketBar(
            instrument=instrument, venue=venue, timeframe=timeframe,
            timestamp=ts, received_at=ts + timedelta(seconds=1),
            open=close - 0.2, high=close + 0.5, low=close - 0.5,
            close=close, volume=100 + i, volume_type=volume_type,
        ))
    return result


class ContractTests(unittest.TestCase):
    def test_rejects_naive_timestamp(self):
        with self.assertRaises(ValueError):
            MarketBar("BTCUSDT", "BINANCE", "M5", datetime(2025,1,1),
                      datetime(2025,1,1,tzinfo=UTC), 10, 11, 9, 10)

    def test_rejects_invalid_ohlc(self):
        ts = BASE
        with self.assertRaises(ValueError):
            MarketBar("BTCUSDT", "BINANCE", "M5", ts, ts, 10, 9, 8, 10)


class ForecastTests(unittest.TestCase):
    def test_baselines_return_two_models_and_respect_event_and_receipt_cutoffs(self):
        bars = make_bars([100, 101, 102, 101, 103])
        forecasts = forecast_baselines(bars, horizon_bars=2, issued_at=bars[-1].received_at)
        self.assertEqual({x.model_name for x in forecasts},
                         {"naive_random_walk", "historical_mean"})
        self.assertTrue(all(x.data_cutoff_at == bars[-1].timestamp for x in forecasts))
        self.assertTrue(all(x.data_received_cutoff_at == bars[-1].received_at for x in forecasts))
        self.assertTrue(all(x.horizon_bars == 2 for x in forecasts))

    def test_rejects_issue_before_data_receipt(self):
        bars = make_bars([100, 101])
        with self.assertRaises(ValueError):
            forecast_baselines(bars, issued_at=bars[-1].timestamp)

    def test_forecast_ids_are_deterministic_and_metadata_is_immutable(self):
        bars = make_bars([100, 101, 102])
        first = forecast_baselines(bars, issued_at=bars[-1].received_at)
        second = forecast_baselines(bars, issued_at=bars[-1].received_at)
        self.assertEqual([x.forecast_id for x in first], [x.forecast_id for x in second])
        with self.assertRaises(TypeError):
            first[0].metadata["changed"] = True

    def test_rejects_open_bar(self):
        bars = make_bars([100, 101])
        with self.assertRaises(ValueError):
            forecast_baselines([bars[0], replace(bars[1], is_closed=False)])


class ScannerTests(unittest.TestCase):
    def test_empty_before_warmup_complete(self):
        bars = make_bars([100, 100.1, 100.2, 100.3, 100.4])
        self.assertEqual(scan_bars(bars, ScannerConfig(lookback=5, atr_period=3)), [])

    def test_detects_external_range_sweep(self):
        bars = make_bars([100, 100.1, 100.2, 100.3, 100.4, 100.5])
        candidates = scan_bars(bars, ScannerConfig(lookback=5, atr_period=3))
        self.assertTrue(any(
            x.setup_type == "erl_sweep_reversal" and x.direction == "bearish"
            for x in candidates
        ))

    def test_detects_internal_range_sweep(self):
        bars = make_bars([101, 102, 100, 100.1, 100.2, 100.5])
        candidates = scan_bars(bars, ScannerConfig(lookback=5, atr_period=3))
        self.assertTrue(any(x.setup_type == "irl_sweep_reversal" for x in candidates))

    def test_unknown_volume_does_not_receive_volume_score(self):
        traded = make_bars([100, 100.1, 100.2, 100.3, 100.4, 100.5])
        unknown = make_bars([100, 100.1, 100.2, 100.3, 100.4, 100.5],
                            volume_type="unknown")
        a = next(x for x in scan_bars(traded, ScannerConfig(lookback=5, atr_period=3))
                 if x.setup_type == "erl_sweep_reversal")
        b = next(x for x in scan_bars(unknown, ScannerConfig(lookback=5, atr_period=3))
                 if x.setup_type == "erl_sweep_reversal")
        self.assertEqual(a.evidence_score - b.evidence_score, 10)

    def test_scan_is_deterministic(self):
        closes = [100,100.2,100.1,100.4,100.3,100.5,100.4,100.7,100.6,100.8,
                  100.7,101.0,100.9,101.2,101.1,101.4,101.3,101.6,101.5,101.8,
                  101.7,103.0]
        bars = make_bars(closes)
        cfg = ScannerConfig(lookback=5, atr_period=3, minimum_evidence_score=0)
        first, second = scan_bars(bars, cfg), scan_bars(bars, cfg)
        self.assertEqual([x.setup_id for x in first], [x.setup_id for x in second])
        self.assertTrue(all(0 <= x.evidence_score <= 100 for x in first))

    def test_rejects_mixed_series(self):
        bars = make_bars([100,101,102,103,104,105])
        bars[-1] = replace(bars[-1], instrument="ETHUSDT")
        with self.assertRaises(ValueError):
            scan_bars(bars, ScannerConfig(lookback=3, atr_period=2))


class ReplayTests(unittest.TestCase):
    def test_replay_walks_forward_and_is_repeatable(self):
        bars = make_bars([100,101,102,101,103,104,103,105])
        kwargs = dict(lookback_bars=3, horizon_bars=1,
                      scanner_config=ScannerConfig(lookback=3, atr_period=2,
                                                   minimum_evidence_score=0))
        result = replay_history(bars, **kwargs)
        repeated = replay_history(bars, **kwargs)
        self.assertGreater(result.evaluated_forecasts, 0)
        self.assertTrue(all(x.actual_return is not None for x in result.forecasts))
        self.assertTrue(all(x.data_cutoff_at <= x.data_received_cutoff_at <= x.issued_at
                            for x in result.forecasts))
        self.assertEqual([x.forecast_id for x in result.forecasts],
                         [x.forecast_id for x in repeated.forecasts])


if __name__ == "__main__":
    unittest.main()
