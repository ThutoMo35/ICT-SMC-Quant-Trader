"""Timestamp-safe parser and quality checks for Binance USD-M historical klines.

No network, account, credential, or order functionality is included. Historical
receipt times are explicitly simulated from candle close plus a caller-selected
latency because exchange klines do not contain the original client receive time.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
from math import isfinite
from typing import Iterable, Sequence

from .contracts import MarketBar

UTC = timezone.utc

_INTERVAL_MS = {
    "1m": 60_000,
    "3m": 180_000,
    "5m": 300_000,
    "15m": 900_000,
    "30m": 1_800_000,
    "1h": 3_600_000,
    "2h": 7_200_000,
    "4h": 14_400_000,
    "6h": 21_600_000,
    "8h": 28_800_000,
    "12h": 43_200_000,
    "1d": 86_400_000,
    "3d": 259_200_000,
    "1w": 604_800_000,
}


def _require_utc(value: datetime, name: str) -> None:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{name} must be timezone-aware")
    if value.utcoffset() != timedelta(0):
        raise ValueError(f"{name} must be UTC")


def _from_epoch_ms(value: int) -> datetime:
    seconds, milliseconds = divmod(value, 1000)
    return datetime.fromtimestamp(seconds, tz=UTC).replace(microsecond=milliseconds * 1000)


def _number(value: object, name: str) -> float:
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be numeric") from exc
    if not isfinite(result):
        raise ValueError(f"{name} must be finite")
    return result


@dataclass(frozen=True, slots=True)
class HistoricalDataQuality:
    input_rows: int
    accepted_rows: int
    excluded_unavailable_rows: int
    gap_count: int
    missing_candles: int
    misaligned_gap_count: int
    missing_open_time_preview: tuple[datetime, ...]
    duplicate_open_times: int = 0

    @property
    def contiguous(self) -> bool:
        return self.gap_count == 0 and self.misaligned_gap_count == 0


@dataclass(frozen=True, slots=True)
class HistoricalBarBatch:
    instrument: str
    timeframe: str
    venue: str
    source: str
    retrieved_at: datetime
    availability_delay_ms: int
    availability_policy: str
    bars: tuple[MarketBar, ...]
    quality: HistoricalDataQuality
    content_sha256: str
    synthetic_market_data: bool = False
    availability_timestamps_assumed: bool = True


def parse_binance_usdm_klines(
    rows: Iterable[Sequence[object]],
    *,
    symbol: str,
    interval: str,
    retrieved_at: datetime,
    availability_delay_ms: int = 1_000,
    require_contiguous: bool = False,
) -> HistoricalBarBatch:
    """Parse the 12-field USD-M kline response into closed UTC MarketBars.

    The returned MarketBar.received_at is an explicitly assumed historical
    availability time: candle close + 1 ms + availability_delay_ms. It is not
    represented as an observed client receipt timestamp. The actual retrieval
    timestamp is retained separately on HistoricalBarBatch.
    """
    _require_utc(retrieved_at, "retrieved_at")
    if not symbol or not symbol.strip():
        raise ValueError("symbol is required")
    if interval not in _INTERVAL_MS:
        raise ValueError(f"unsupported fixed-duration interval: {interval}")
    if isinstance(availability_delay_ms, bool) or not isinstance(availability_delay_ms, int) or availability_delay_ms < 0:
        raise ValueError("availability_delay_ms must be a non-negative integer")
    if not isinstance(require_contiguous, bool):
        raise ValueError("require_contiguous must be boolean")

    raw_rows = [tuple(row) for row in rows]
    if not raw_rows:
        raise ValueError("at least one kline row is required")

    interval_ms = _INTERVAL_MS[interval]
    retrieved_ms = int(retrieved_at.timestamp() * 1000)
    normalized: list[tuple[int, int, float, float, float, float, float]] = []
    canonical_rows: list[list[str]] = []
    previous_open_ms: int | None = None

    for row_number, row in enumerate(raw_rows):
        if len(row) != 12:
            raise ValueError(f"row {row_number} must contain exactly 12 kline fields")
        try:
            open_ms = int(row[0])
            close_ms = int(row[6])
            trade_count = int(row[8])
        except (TypeError, ValueError) as exc:
            raise ValueError(f"row {row_number} has invalid integer fields") from exc

        if open_ms < 0 or close_ms < open_ms or trade_count < 0:
            raise ValueError(f"row {row_number} has invalid time or trade-count values")
        if close_ms != open_ms + interval_ms - 1:
            raise ValueError(f"row {row_number} close time does not match {interval}")
        if previous_open_ms is not None and open_ms <= previous_open_ms:
            kind = "duplicate" if open_ms == previous_open_ms else "out-of-order"
            raise ValueError(f"{kind} kline open time at row {row_number}")
        previous_open_ms = open_ms

        open_price = _number(row[1], "open")
        high_price = _number(row[2], "high")
        low_price = _number(row[3], "low")
        close_price = _number(row[4], "close")
        volume = _number(row[5], "volume")
        quote_volume = _number(row[7], "quote_volume")
        taker_buy_base = _number(row[9], "taker_buy_base_volume")
        taker_buy_quote = _number(row[10], "taker_buy_quote_volume")
        _number(row[11], "ignore")
        if min(volume, quote_volume, taker_buy_base, taker_buy_quote) < 0:
            raise ValueError(f"row {row_number} contains negative volume")
        if taker_buy_base > volume + max(1e-9, volume * 1e-9):
            raise ValueError(f"row {row_number} taker-buy base volume exceeds total volume")
        if taker_buy_quote > quote_volume + max(1e-8, quote_volume * 1e-9):
            raise ValueError(f"row {row_number} taker-buy quote volume exceeds total quote volume")
        if high_price < max(open_price, close_price, low_price):
            raise ValueError(f"row {row_number} has inconsistent high price")
        if low_price > min(open_price, close_price, high_price):
            raise ValueError(f"row {row_number} has inconsistent low price")

        normalized.append((
            open_ms, close_ms, open_price, high_price, low_price, close_price, volume
        ))
        canonical_rows.append([str(value) for value in row])

    bars: list[MarketBar] = []
    excluded = 0
    for open_ms, close_ms, open_price, high_price, low_price, close_price, volume in normalized:
        assumed_available_ms = close_ms + 1 + availability_delay_ms
        if close_ms >= retrieved_ms or assumed_available_ms > retrieved_ms:
            excluded += 1
            continue
        bars.append(MarketBar(
            instrument=symbol.strip().upper(),
            venue="BINANCE_FUTURES_USDM",
            timeframe=interval,
            timestamp=_from_epoch_ms(open_ms),
            received_at=_from_epoch_ms(assumed_available_ms),
            open=open_price,
            high=high_price,
            low=low_price,
            close=close_price,
            volume=volume,
            volume_type="exchange_traded",
            is_closed=True,
            source_id=f"binance-usdm:{symbol.strip().upper()}:{interval}:{open_ms}",
        ))

    if not bars:
        raise ValueError("no completed and available klines remain at retrieved_at")

    gap_count = 0
    missing_candles = 0
    misaligned_gap_count = 0
    missing_preview: list[datetime] = []
    for previous, current in zip(bars, bars[1:]):
        delta_ms = int((current.timestamp - previous.timestamp).total_seconds() * 1000)
        if delta_ms == interval_ms:
            continue
        gap_count += 1
        if delta_ms > interval_ms and delta_ms % interval_ms == 0:
            missing_here = delta_ms // interval_ms - 1
            missing_candles += missing_here
            for offset in range(1, missing_here + 1):
                if len(missing_preview) >= 100:
                    break
                missing_preview.append(previous.timestamp + timedelta(milliseconds=interval_ms * offset))
        else:
            misaligned_gap_count += 1

    quality = HistoricalDataQuality(
        input_rows=len(raw_rows),
        accepted_rows=len(bars),
        excluded_unavailable_rows=excluded,
        gap_count=gap_count,
        missing_candles=missing_candles,
        misaligned_gap_count=misaligned_gap_count,
        missing_open_time_preview=tuple(missing_preview),
    )
    if require_contiguous and not quality.contiguous:
        raise ValueError(
            f"historical series is not contiguous: {gap_count} gaps, "
            f"{missing_candles} missing candles, {misaligned_gap_count} misaligned gaps"
        )

    canonical = json.dumps(canonical_rows, ensure_ascii=False, separators=(",", ":"))
    digest = sha256(canonical.encode("utf-8")).hexdigest()
    delay_policy = f"assumed_close_plus_1ms_plus_{availability_delay_ms}ms"
    return HistoricalBarBatch(
        instrument=symbol.strip().upper(),
        timeframe=interval,
        venue="BINANCE_FUTURES_USDM",
        source="BINANCE_USDM_REST_KLINES",
        retrieved_at=retrieved_at,
        availability_delay_ms=availability_delay_ms,
        availability_policy=delay_policy,
        bars=tuple(bars),
        quality=quality,
        content_sha256=digest,
    )
