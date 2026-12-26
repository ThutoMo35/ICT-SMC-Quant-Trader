from datetime import datetime, timezone

from ict_smc_quant.dataset_adapters import m1_bid_to_market_bars
from ict_smc_quant.m1_data import load_m1_bid_csv
import io


def test_m1_bid_dataset_maps_to_closed_point_in_time_market_bars():
    dataset = load_m1_bid_csv(
        io.StringIO("timestamp,open,high,low,close\n1672531200000,1,1.2,0.9,1.1\n"),
        instrument="EURUSD",
        source_file_sha256="b" * 64,
    )
    bars = m1_bid_to_market_bars(dataset, venue="DUKASCOPY", dataset_serial="DS-20230101-000001")
    assert len(bars) == 1
    assert bars[0].timeframe == "M1"
    assert bars[0].is_closed
    assert bars[0].timestamp == datetime(2023, 1, 1, 0, 1, tzinfo=timezone.utc)
    assert bars[0].received_at == bars[0].timestamp
    assert bars[0].source_id.endswith("DS-20230101-000001")
