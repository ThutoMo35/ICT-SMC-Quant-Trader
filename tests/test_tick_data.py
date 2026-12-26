import io
import lzma
import struct
from datetime import datetime, timezone

import pytest

from ict_smc_quant.tick_data import parse_bid_ask_csv, parse_bi5_ticks

UTC = timezone.utc


def test_parse_bi5_bid_ask_records_and_provenance():
    raw = struct.pack(">IIIff", 1234, 110500, 110400, 2.5, 3.5)
    ticks = list(parse_bi5_ticks(lzma.compress(raw), instrument="EURUSD",
        hour_start_utc=datetime(2026, 1, 1, tzinfo=UTC), price_scale=100000,
        source_file_sha256="a" * 64))
    assert len(ticks) == 1
    assert ticks[0].bid == pytest.approx(1.104)
    assert ticks[0].ask == pytest.approx(1.105)
    assert ticks[0].timestamp.microsecond == 234000
    assert ticks[0].source_file_sha256 == "a" * 64


def test_bi5_rejects_bad_record_length_and_hour_offset():
    with pytest.raises(ValueError, match="multiple"):
        list(parse_bi5_ticks(lzma.compress(b"bad"), instrument="EURUSD",
            hour_start_utc=datetime(2026, 1, 1, tzinfo=UTC), price_scale=100000))
    raw = struct.pack(">IIIff", 3600000, 110500, 110400, 1.0, 1.0)
    with pytest.raises(ValueError, match="outside"):
        list(parse_bi5_ticks(lzma.compress(raw), instrument="EURUSD",
            hour_start_utc=datetime(2026, 1, 1, tzinfo=UTC), price_scale=100000))


def test_csv_parser_checks_utc_bid_ask_and_volumes():
    rows = "timestamp,T_BID,T_ASK,bid_volume,ask_volume\n2026-01-01T00:00:00Z,1.104,1.105,3,4\n"
    ticks = list(parse_bid_ask_csv(io.StringIO(rows), instrument="EURUSD", source_id="fixture"))
    assert ticks[0].bid_volume == 3
    assert ticks[0].ask_volume == 4
    with pytest.raises(ValueError, match="offset"):
        list(parse_bid_ask_csv(io.StringIO(
            "timestamp,bid,ask\n2026-01-01 00:00:00,1.1,1.2\n"),
            instrument="EURUSD", source_id="fixture"))
    with pytest.raises(ValueError, match="ask"):
        list(parse_bid_ask_csv(io.StringIO(
            "timestamp,bid,ask\n2026-01-01T00:00:00Z,1.2,1.1\n"),
            instrument="EURUSD", source_id="fixture"))


def test_csv_parser_rejects_out_of_order_rows():
    rows = "timestamp,bid,ask\n2026-01-01T00:00:01Z,1.1,1.2\n2026-01-01T00:00:00Z,1.1,1.2\n"
    with pytest.raises(ValueError, match="chronological"):
        list(parse_bid_ask_csv(io.StringIO(rows), instrument="EURUSD", source_id="fixture"))
