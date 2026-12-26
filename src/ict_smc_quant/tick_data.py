"""Streaming parsers for Dukascopy BI5 and normalized Bid/Ask CSV ticks.

Research-only: reads caller-supplied files; no network, broker or order access.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import csv
import gzip
import hashlib
import lzma
import math
from pathlib import Path
import struct
from typing import TextIO

UTC = timezone.utc
_BI5_RECORD = struct.Struct(">IIIff")  # ms offset, ask, bid, ask volume, bid volume


@dataclass(frozen=True, slots=True)
class TickQuote:
    instrument: str
    source_id: str
    timestamp: datetime
    bid: float
    ask: float
    bid_volume: float
    ask_volume: float
    sequence: int
    source_file_sha256: str

    def __post_init__(self) -> None:
        if not self.instrument.strip() or not self.source_id.strip():
            raise ValueError("instrument and source_id are required")
        if self.timestamp.tzinfo is None or self.timestamp.utcoffset() != timedelta(0):
            raise ValueError("tick timestamp must be timezone-aware UTC")
        if not all(math.isfinite(v) for v in (self.bid, self.ask, self.bid_volume, self.ask_volume)):
            raise ValueError("tick values must be finite")
        if self.bid <= 0 or self.ask <= 0 or self.ask < self.bid:
            raise ValueError("tick prices must be positive and ask must be >= bid")
        if self.bid_volume < 0 or self.ask_volume < 0 or self.sequence < 0:
            raise ValueError("tick volumes and sequence must be non-negative")
        if len(self.source_file_sha256) != 64:
            raise ValueError("source_file_sha256 must be a SHA-256 hex digest")


def sha256_file(path: str | Path, *, chunk_size: int = 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(chunk_size), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _decode_bi5(payload: bytes) -> bytes:
    if not payload:
        return b""
    try:
        return lzma.decompress(payload, format=lzma.FORMAT_AUTO)
    except lzma.LZMAError as exc:
        raise ValueError("invalid or unsupported BI5 LZMA stream") from exc


def parse_bi5_ticks(
    source: str | Path | bytes, *, instrument: str, hour_start_utc: datetime,
    price_scale: float, source_id: str = "dukascopy",
    source_file_sha256: str | None = None,
):
    """Yield 20-byte big-endian BI5 ticks; price_scale is instrument-specific."""
    if hour_start_utc.tzinfo is None or hour_start_utc.utcoffset() != timedelta(0):
        raise ValueError("hour_start_utc must be timezone-aware UTC")
    if (hour_start_utc.minute, hour_start_utc.second, hour_start_utc.microsecond) != (0, 0, 0):
        raise ValueError("hour_start_utc must be aligned to the start of an hour")
    if not math.isfinite(price_scale) or price_scale <= 0:
        raise ValueError("price_scale must be positive and finite")
    if isinstance(source, bytes):
        compressed = source
        digest = source_file_sha256 or hashlib.sha256(source).hexdigest()
    else:
        path = Path(source)
        digest = source_file_sha256 or sha256_file(path)
        compressed = path.read_bytes()
    raw = _decode_bi5(compressed)
    if len(raw) % _BI5_RECORD.size:
        raise ValueError("BI5 payload length is not a multiple of 20-byte tick records")
    for sequence, (offset_ms, ask_raw, bid_raw, ask_volume, bid_volume) in enumerate(_BI5_RECORD.iter_unpack(raw)):
        if offset_ms >= 3_600_000:
            raise ValueError("BI5 tick millisecond offset falls outside its hour")
        yield TickQuote(
            instrument, source_id, hour_start_utc + timedelta(milliseconds=offset_ms),
            bid_raw / price_scale, ask_raw / price_scale, float(bid_volume),
            float(ask_volume), sequence, digest,
        )


def _parse_timestamp(value: str) -> datetime:
    text = value.strip()
    if not text:
        raise ValueError("timestamp is required")
    if text.isdigit():
        return datetime.fromtimestamp(int(text) / 1000.0, tz=UTC)
    normalized = text[:-1] + "+00:00" if text.endswith(("Z", "z")) else text
    parsed = datetime.fromisoformat(normalized)
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("CSV timestamps must include a UTC offset or Z suffix")
    return parsed.astimezone(UTC)


def _field(row: dict[str, str], names: tuple[str, ...]) -> str:
    normalized = {key.strip().lower(): value for key, value in row.items() if key}
    for name in names:
        value = normalized.get(name)
        if value is not None and value.strip():
            return value.strip()
    raise ValueError(f"missing required CSV field; expected one of {names}")


def parse_bid_ask_csv(
    source: str | Path | TextIO, *, instrument: str, source_id: str,
    source_file_sha256: str | None = None,
):
    """Yield normalized Bid/Ask CSV or CSV.GZ rows; optional volumes default to zero."""
    if not instrument.strip() or not source_id.strip():
        raise ValueError("instrument and source_id are required")
    close_after = False
    if hasattr(source, "read"):
        handle = source
        digest = source_file_sha256 or hashlib.sha256(b"").hexdigest()
    else:
        path = Path(source)
        digest = source_file_sha256 or sha256_file(path)
        handle = gzip.open(path, "rt", encoding="utf-8-sig", newline="") if path.suffix.lower() == ".gz" else path.open("r", encoding="utf-8-sig", newline="")
        close_after = True
    try:
        reader = csv.DictReader(handle)
        previous = None
        for sequence, row in enumerate(reader):
            timestamp = _parse_timestamp(_field(row, ("timestamp", "time", "datetime", "date")))
            normalized = {key.strip().lower(): value for key, value in row.items() if key}
            bid_volume = next((v for k, v in normalized.items() if k in {"bid_volume", "volume_bid", "bidvol"} and v.strip()), "0")
            ask_volume = next((v for k, v in normalized.items() if k in {"ask_volume", "volume_ask", "askvol"} and v.strip()), "0")
            if previous is not None and timestamp < previous:
                raise ValueError("CSV ticks must be chronological; out-of-order row rejected")
            yield TickQuote(
                instrument, source_id, timestamp,
                float(_field(row, ("bid", "t_bid", "bid_price"))),
                float(_field(row, ("ask", "t_ask", "ask_price"))),
                float(bid_volume), float(ask_volume), sequence, digest,
            )
            previous = timestamp
    finally:
        if close_after:
            handle.close()
