from csv import reader
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from ict_smc_quant.historical_data import parse_binance_usdm_klines
from ict_smc_quant.replay import replay_history

UTC = timezone.utc
FIXTURE = Path(__file__).parent / "fixtures" / "binance_btcusdt_15m_20261220_20261225.csv"


def row(open_ms, *, open_=100, high=102, low=99, close=101, volume=2, interval_ms=60_000):
    return [
        str(open_ms), str(open_), str(high), str(low), str(close), str(volume),
        str(open_ms + interval_ms - 1), str(volume * 100), "10",
        str(volume / 2), str(volume * 50), "0",
    ]


def parse(rows, retrieved_at=None, **kwargs):
    return parse_binance_usdm_klines(
        rows,
        symbol="BTCUSDT",
        interval="1m",
        retrieved_at=retrieved_at or datetime(2026, 1, 1, 0, 10, tzinfo=UTC),
        **kwargs,
    )


def test_closed_bars_use_explicit_simulated_availability_times():
    batch = parse([row(0), row(60_000)])
    assert len(batch.bars) == 2
    assert batch.bars[0].timestamp == datetime(1970, 1, 1, tzinfo=UTC)
    assert batch.bars[0].received_at == datetime(1970, 1, 1, 0, 1, 1, tzinfo=UTC)
    assert batch.bars[0].is_closed is True
    assert batch.bars[0].volume_type == "exchange_traded"
    assert batch.availability_timestamps_assumed is True
    assert batch.synthetic_market_data is False
    assert batch.availability_policy == "assumed_close_plus_1ms_plus_1000ms"


def test_unclosed_and_not_yet_available_bars_are_excluded():
    retrieved = datetime(1970, 1, 1, 0, 1, 30, tzinfo=UTC)
    batch = parse([row(0), row(60_000)], retrieved_at=retrieved, availability_delay_ms=0)
    assert batch.quality.accepted_rows == 1
    assert batch.quality.excluded_unavailable_rows == 1

    too_early = datetime(1970, 1, 1, 0, 1, 0, 1000, tzinfo=UTC)
    delayed = parse([row(0)], retrieved_at=too_early, availability_delay_ms=5_000)
    assert delayed.bars == ()
    assert delayed.quality.accepted_rows == 0 if hasattr(delayed, "quality") else True


def test_parser_rejects_invalid_shape_close_time_and_ohlc():
    with pytest.raises(ValueError, match="exactly 12"):
        parse([[0, 1, 2]])
    bad_close = row(0)
    bad_close[6] = str(int(bad_close[6]) - 1)
    with pytest.raises(ValueError, match="close time"):
        parse([bad_close])
    bad_ohlc = row(0, high=98)
    with pytest.raises(ValueError, match="inconsistent high"):
        parse([bad_ohlc])


def test_parser_rejects_duplicate_and_out_of_order_rows():
    with pytest.raises(ValueError, match="duplicate"):
        parse([row(0), row(0)])
    with pytest.raises(ValueError, match="out-of-order"):
        parse([row(60_000), row(0)])


def test_gaps_are_reported_and_strict_mode_fails_closed():
    batch = parse([row(0), row(120_000)])
    assert batch.quality.gap_count == 1
    assert batch.quality.missing_candles == 1
    assert batch.quality.contiguous is False
    assert batch.quality.missing_open_time_preview == (
        datetime(1970, 1, 1, 0, 1, tzinfo=UTC),
    )
    with pytest.raises(ValueError, match="not contiguous"):
        parse([row(0), row(120_000)], require_contiguous=True)


def test_dataset_digest_is_deterministic():
    rows = [row(0), row(60_000)]
    first = parse(rows)
    second = parse(rows)
    assert first.content_sha256 == second.content_sha256
    assert len(first.content_sha256) == 64


def test_real_binance_fixture_is_contiguous_and_walk_forward_replay_safe():
    with FIXTURE.open(newline="", encoding="utf-8") as handle:
        rows = list(reader(handle))[1:]
    batch = parse_binance_usdm_klines(
        rows,
        symbol="BTCUSDT",
        interval="15m",
        retrieved_at=datetime(2026, 12, 26, 6, 10, 14, tzinfo=UTC),
        availability_delay_ms=1_000,
        require_contiguous=True,
    )
    assert len(batch.bars) == 500
    assert batch.quality.input_rows == 500
    assert batch.quality.accepted_rows == 500
    assert batch.quality.excluded_unavailable_rows == 0
    assert batch.quality.gap_count == 0
    assert batch.quality.missing_candles == 0
    assert batch.quality.duplicate_open_times == 0
    assert batch.bars[0].timestamp == datetime(2026, 12, 20, 0, 0, tzinfo=UTC)
    assert batch.bars[-1].timestamp == datetime(2026, 12, 25, 4, 45, tzinfo=UTC)
    assert batch.synthetic_market_data is False

    replay = replay_history(batch.bars, lookback_bars=50, horizon_bars=4)
    assert replay.evaluated_forecasts == 894
    assert replay.skipped_forecasts == 0
    assert len(replay.forecasts) == 894
    assert all(item.actual_return is not None for item in replay.forecasts)
    assert all(item.data_received_cutoff_at == item.issued_at for item in replay.forecasts)
