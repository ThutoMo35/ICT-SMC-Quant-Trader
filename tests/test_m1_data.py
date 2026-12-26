import io
from datetime import datetime, timezone

import pytest

from ict_smc_quant.m1_data import load_m1_bid_csv

HASH = "a" * 64


def test_loads_m1_bid_ohlc_and_converts_unix_milliseconds_to_utc():
    text = (
        "timestamp,open,high,low,close,volume\n"
        "1672531200000,1.0700,1.0710,1.0690,1.0705,12\n"
        "1672531260000,1.0705,1.0720,1.0700,1.0715,15\n"
    )
    data = load_m1_bid_csv(io.StringIO(text), instrument="EURUSD", source_file_sha256=HASH)
    assert data.row_count == 2
    assert data.start == datetime(2023, 1, 1, tzinfo=timezone.utc)
    assert data.end == datetime(2023, 1, 1, 0, 1, tzinfo=timezone.utc)
    assert data.bars[0].close == pytest.approx(1.0705)
    assert data.bars[0].volume == 12
    assert data.bars[0].source_id == "dukascopy_m1_bid"
    assert data.bars[0].source_file_sha256 == HASH


def test_reports_missing_minutes_without_filling_them():
    text = (
        "timestamp,open,high,low,close\n"
        "1672531200000,1.1,1.2,1.0,1.1\n"
        "1672531380000,1.1,1.2,1.0,1.1\n"
    )
    data = load_m1_bid_csv(io.StringIO(text), instrument="EURUSD")
    assert data.row_count == 2
    assert data.missing_minutes == (
        datetime(2023, 1, 1, 0, 1, tzinfo=timezone.utc),
        datetime(2023, 1, 1, 0, 2, tzinfo=timezone.utc),
    )


def test_rejects_duplicate_and_out_of_order_timestamps():
    duplicate = "timestamp,open,high,low,close\n1672531200000,1,2,0.5,1\n1672531200000,1,2,0.5,1\n"
    with pytest.raises(ValueError, match="duplicate"):
        load_m1_bid_csv(io.StringIO(duplicate), instrument="EURUSD")
    out_of_order = "timestamp,open,high,low,close\n1672531260000,1,2,0.5,1\n1672531200000,1,2,0.5,1\n"
    with pytest.raises(ValueError, match="chronological"):
        load_m1_bid_csv(io.StringIO(out_of_order), instrument="EURUSD")


def test_rejects_invalid_ohlc_and_non_millisecond_timestamps():
    bad_ohlc = "timestamp,open,high,low,close\n1672531200000,1,0.9,0.5,1\n"
    with pytest.raises(ValueError, match="high"):
        load_m1_bid_csv(io.StringIO(bad_ohlc), instrument="EURUSD")
    bad_time = "timestamp,open,high,low,close\n2023-01-01,1,2,0.5,1\n"
    with pytest.raises(ValueError, match="milliseconds"):
        load_m1_bid_csv(io.StringIO(bad_time), instrument="EURUSD")


def test_rejects_negative_volume():
    text = "timestamp,open,high,low,close,volume\n1672531200000,1,2,0.5,1,-1\n"
    with pytest.raises(ValueError, match="volume"):
        load_m1_bid_csv(io.StringIO(text), instrument="EURUSD")
