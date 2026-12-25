"""Deterministic, closed-bar ICT/SMC setup candidate detection."""
from __future__ import annotations
from dataclasses import dataclass
from hashlib import sha256
from typing import Iterable
from .contracts import MarketBar, SetupCandidate, SetupState


@dataclass(frozen=True, slots=True)
class ScannerConfig:
    lookback: int = 20
    atr_period: int = 14
    min_displacement_atr: float = 0.8
    minimum_evidence_score: int = 55
    rule_version: str = "deterministic-v1"

    def __post_init__(self) -> None:
        if self.lookback < 3 or self.atr_period < 2:
            raise ValueError("lookback must be >= 3 and atr_period >= 2")
        if self.min_displacement_atr <= 0:
            raise ValueError("min_displacement_atr must be positive")
        if not 0 <= self.minimum_evidence_score <= 100:
            raise ValueError("minimum_evidence_score must be 0..100")


def _true_ranges(bars: list[MarketBar]) -> list[float]:
    out = []
    for i, bar in enumerate(bars):
        prev_close = bars[i - 1].close if i else bar.close
        out.append(max(bar.high - bar.low, abs(bar.high - prev_close), abs(bar.low - prev_close)))
    return out


def _candidate(bar: MarketBar, setup_type: str, direction: str, score: int,
               evidence: dict, reference: float, invalidation: float,
               config: ScannerConfig, zone: tuple[float, float] | None = None) -> SetupCandidate | None:
    if score < config.minimum_evidence_score:
        return None
    raw = "|".join((bar.instrument, bar.venue, bar.timeframe, bar.timestamp.isoformat(),
                    setup_type, direction))
    setup_id = sha256(raw.encode()).hexdigest()[:24]
    return SetupCandidate(
        setup_id=setup_id, instrument=bar.instrument, venue=bar.venue,
        timeframe=bar.timeframe, setup_type=setup_type, direction=direction,
        detected_at=bar.timestamp, evidence_score=min(100, score), evidence=evidence,
        reference_level=reference, invalidation_level=invalidation,
        entry_zone_low=zone[0] if zone else None, entry_zone_high=zone[1] if zone else None,
        state=SetupState.WATCHLIST, rule_version=config.rule_version,
    )


def scan_bars(bars: Iterable[MarketBar], config: ScannerConfig | None = None) -> list[SetupCandidate]:
    """Detect sweeps, three-candle FVGs, BOS and a narrow CISD displacement proxy.

    Only the current and preceding closed bars are used. The CISD proxy is a
    mechanical research approximation, not a complete discretionary ICT rule.
    """
    cfg = config or ScannerConfig()
    data = list(bars)
    if any(not b.is_closed for b in data):
        raise ValueError("scanner accepts closed bars only")
    if any(data[i].timestamp >= data[i + 1].timestamp for i in range(len(data) - 1)):
        raise ValueError("bars must be strictly chronological")
    if len({(b.instrument, b.venue, b.timeframe) for b in data}) > 1:
        raise ValueError("scan_bars accepts one instrument/venue/timeframe series at a time")
    if len(data) < max(cfg.lookback, cfg.atr_period) + 1:
        return []
    ranges = _true_ranges(data)
    candidates: list[SetupCandidate] = []
    for i in range(max(cfg.lookback, cfg.atr_period), len(data)):
        bar = data[i]
        prior = data[max(0, i - cfg.lookback):i]
        prior_high = max(x.high for x in prior)
        prior_low = min(x.low for x in prior)
        atr_window = ranges[max(0, i - cfg.atr_period + 1):i + 1]
        atr = sum(atr_window) / len(atr_window) if atr_window else 0.0
        body = abs(bar.close - bar.open)
        displacement = atr > 0 and body >= cfg.min_displacement_atr * atr
        bullish, bearish = bar.close > bar.open, bar.close < bar.open
        volume_score = 5 if bar.volume_type in {"exchange_traded", "tick"} and bar.volume > 0 else 0

        if bar.low < prior_low and bar.close > prior_low:
            evidence = {"liquidity_sweep": "sell_side", "close_reclaimed_level": True}
            score = 20 + 20 + (15 if displacement else 8) + volume_score + 12 + 5 + 5
            item = _candidate(bar, "liquidity_sweep_reversal", "bullish", score, evidence,
                              prior_low, bar.low, cfg, (bar.low, prior_low))
            if item: candidates.append(item)
        if bar.high > prior_high and bar.close < prior_high:
            evidence = {"liquidity_sweep": "buy_side", "close_reclaimed_level": True}
            score = 20 + 20 + (15 if displacement else 8) + volume_score + 12 + 5 + 5
            item = _candidate(bar, "liquidity_sweep_reversal", "bearish", score, evidence,
                              prior_high, bar.high, cfg, (prior_high, bar.high))
            if item: candidates.append(item)

        if i >= 2:
            two_back = data[i - 2]
            if bar.low > two_back.high:
                gap = bar.low - two_back.high
                evidence = {"fvg": "bullish", "gap_size": gap, "three_candle_confirmed": True}
                score = 20 + 12 + (15 if displacement else 8) + volume_score + 12 + 5 + 5
                item = _candidate(bar, "fvg_continuation", "bullish", score, evidence,
                                  two_back.high, two_back.high, cfg, (two_back.high, bar.low))
                if item: candidates.append(item)
            if bar.high < two_back.low:
                gap = two_back.low - bar.high
                evidence = {"fvg": "bearish", "gap_size": gap, "three_candle_confirmed": True}
                score = 20 + 12 + (15 if displacement else 8) + volume_score + 12 + 5 + 5
                item = _candidate(bar, "fvg_continuation", "bearish", score, evidence,
                                  two_back.low, two_back.low, cfg, (bar.high, two_back.low))
                if item: candidates.append(item)

        if bar.close > prior_high:
            evidence = {"structure_break": "bullish_bos", "close_beyond_prior_high": True}
            score = 20 + 8 + (15 if displacement else 8) + volume_score + 12 + 5 + 5
            item = _candidate(bar, "bos_continuation", "bullish", score, evidence,
                              prior_high, prior_low, cfg)
            if item: candidates.append(item)
        if bar.close < prior_low:
            evidence = {"structure_break": "bearish_bos", "close_beyond_prior_low": True}
            score = 20 + 8 + (15 if displacement else 8) + volume_score + 12 + 5 + 5
            item = _candidate(bar, "bos_continuation", "bearish", score, evidence,
                              prior_low, prior_high, cfg)
            if item: candidates.append(item)

        if displacement and bullish and bar.close > data[i - 1].high:
            evidence = {"cisd_proxy": "bullish_delivery_shift", "displacement_atr": body / atr}
            score = 16 + 12 + 15 + volume_score + 14 + 5 + 5
            item = _candidate(bar, "cisd_displacement_proxy", "bullish", score, evidence,
                              data[i - 1].high, bar.low, cfg)
            if item: candidates.append(item)
        if displacement and bearish and bar.close < data[i - 1].low:
            evidence = {"cisd_proxy": "bearish_delivery_shift", "displacement_atr": body / atr}
            score = 16 + 12 + 15 + volume_score + 14 + 5 + 5
            item = _candidate(bar, "cisd_displacement_proxy", "bearish", score, evidence,
                              data[i - 1].low, bar.high, cfg)
            if item: candidates.append(item)

    unique = {candidate.setup_id: candidate for candidate in candidates}
    return sorted(unique.values(), key=lambda x: (x.detected_at, x.setup_type, x.direction))
