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
    internal_lookback: int | None = None
    min_displacement_atr: float = 0.8
    minimum_evidence_score: int = 55
    rule_version: str = "deterministic-v1"

    def __post_init__(self) -> None:
        if self.lookback < 3 or self.atr_period < 2:
            raise ValueError("lookback must be >= 3 and atr_period >= 2")
        if self.internal_lookback is not None:
            if self.internal_lookback < 2 or self.internal_lookback >= self.lookback:
                raise ValueError("internal_lookback must be >= 2 and < lookback")
        if self.min_displacement_atr <= 0:
            raise ValueError("min_displacement_atr must be positive")
        if not 0 <= self.minimum_evidence_score <= 100:
            raise ValueError("minimum_evidence_score must be 0..100")

    @property
    def effective_internal_lookback(self) -> int:
        return self.internal_lookback or max(2, self.lookback // 4)


def _true_ranges(bars: list[MarketBar]) -> list[float]:
    out = []
    for i, bar in enumerate(bars):
        prev_close = bars[i - 1].close if i else bar.close
        out.append(max(bar.high - bar.low, abs(bar.high - prev_close), abs(bar.low - prev_close)))
    return out


def _candidate(bar: MarketBar, setup_type: str, direction: str,
               components: dict[str, int], evidence: dict,
               reference: float, invalidation: float, config: ScannerConfig,
               zone: tuple[float, float] | None = None) -> SetupCandidate | None:
    score = min(100, sum(components.values()))
    if score < config.minimum_evidence_score:
        return None
    evidence = {
        **evidence,
        "score_components": components,
        "volume_type": bar.volume_type,
        "score_is_probability": False,
    }
    raw = "|".join((bar.instrument, bar.venue, bar.timeframe, bar.timestamp.isoformat(),
                    setup_type, direction))
    setup_id = sha256(raw.encode()).hexdigest()[:24]
    return SetupCandidate(
        setup_id=setup_id, instrument=bar.instrument, venue=bar.venue,
        timeframe=bar.timeframe, setup_type=setup_type, direction=direction,
        detected_at=bar.timestamp, evidence_score=score, evidence=evidence,
        reference_level=reference, invalidation_level=invalidation,
        entry_zone_low=zone[0] if zone else None, entry_zone_high=zone[1] if zone else None,
        state=SetupState.WATCHLIST, rule_version=config.rule_version,
    )


def scan_bars(bars: Iterable[MarketBar], config: ScannerConfig | None = None) -> list[SetupCandidate]:
    """Detect rolling-range IRL/ERL sweeps, FVGs, BOS and a narrow CISD proxy.

    IRL/ERL are operationalized as nested rolling ranges: the shorter range is
    the internal reference; the configured lookback is the external reference.
    This is a reproducible scanner convention, not a universal ICT definition.
    Only the current and preceding closed bars are used. CISD is a mechanical
    displacement proxy, not a complete discretionary ICT definition.
    """
    cfg = config or ScannerConfig()
    data = list(bars)
    if any(not b.is_closed for b in data):
        raise ValueError("scanner accepts closed bars only")
    if any(data[i].timestamp >= data[i + 1].timestamp for i in range(len(data) - 1)):
        raise ValueError("bars must be strictly chronological")
    if len({(b.instrument, b.venue, b.timeframe) for b in data}) > 1:
        raise ValueError("scan_bars accepts one instrument/venue/timeframe series at a time")
    internal_n = cfg.effective_internal_lookback
    if len(data) < max(cfg.lookback, cfg.atr_period, internal_n) + 1:
        return []
    ranges = _true_ranges(data)
    candidates: list[SetupCandidate] = []
    for i in range(max(cfg.lookback, cfg.atr_period, internal_n), len(data)):
        bar = data[i]
        prior = data[i - cfg.lookback:i]
        internal = data[i - internal_n:i]
        prior_high, prior_low = max(x.high for x in prior), min(x.low for x in prior)
        internal_high, internal_low = max(x.high for x in internal), min(x.low for x in internal)
        atr_window = ranges[max(0, i - cfg.atr_period + 1):i + 1]
        atr = sum(atr_window) / len(atr_window) if atr_window else 0.0
        body = abs(bar.close - bar.open)
        displacement = atr > 0 and body >= cfg.min_displacement_atr * atr
        bullish, bearish = bar.close > bar.open, bar.close < bar.open
        volume_score = (10 if bar.volume_type == "exchange_traded" and bar.volume > 0
                        else 4 if bar.volume_type == "tick" and bar.volume > 0 else 0)
        candle_score = 15 if displacement else 8

        # Prefer the outer-range label when both nested levels are swept.
        if bar.low < prior_low and bar.close > prior_low:
            components = {"structure": 15, "liquidity": 20, "candle": candle_score,
                          "volume": volume_score, "price_action": 15, "regime": 0, "execution": 0}
            item = _candidate(bar, "erl_sweep_reversal", "bullish", components,
                              {"liquidity_sweep": "sell_side", "range_class": "ERL",
                               "range_boundary": prior_low, "close_reclaimed_level": True},
                              prior_low, bar.low, cfg, (bar.low, prior_low))
            if item: candidates.append(item)
        elif bar.low < internal_low and bar.close > internal_low:
            components = {"structure": 15, "liquidity": 18, "candle": candle_score,
                          "volume": volume_score, "price_action": 15, "regime": 0, "execution": 0}
            item = _candidate(bar, "irl_sweep_reversal", "bullish", components,
                              {"liquidity_sweep": "sell_side", "range_class": "IRL",
                               "range_boundary": internal_low, "close_reclaimed_level": True},
                              internal_low, bar.low, cfg, (bar.low, internal_low))
            if item: candidates.append(item)

        if bar.high > prior_high and bar.close < prior_high:
            components = {"structure": 15, "liquidity": 20, "candle": candle_score,
                          "volume": volume_score, "price_action": 15, "regime": 0, "execution": 0}
            item = _candidate(bar, "erl_sweep_reversal", "bearish", components,
                              {"liquidity_sweep": "buy_side", "range_class": "ERL",
                               "range_boundary": prior_high, "close_reclaimed_level": True},
                              prior_high, bar.high, cfg, (prior_high, bar.high))
            if item: candidates.append(item)
        elif bar.high > internal_high and bar.close < internal_high:
            components = {"structure": 15, "liquidity": 18, "candle": candle_score,
                          "volume": volume_score, "price_action": 15, "regime": 0, "execution": 0}
            item = _candidate(bar, "irl_sweep_reversal", "bearish", components,
                              {"liquidity_sweep": "buy_side", "range_class": "IRL",
                               "range_boundary": internal_high, "close_reclaimed_level": True},
                              internal_high, bar.high, cfg, (internal_high, bar.high))
            if item: candidates.append(item)

        if i >= 2:
            two_back = data[i - 2]
            if bar.low > two_back.high:
                components = {"structure": 15, "liquidity": 12, "candle": candle_score,
                              "volume": volume_score, "price_action": 12, "regime": 0, "execution": 0}
                item = _candidate(bar, "fvg_continuation", "bullish", components,
                                  {"fvg": "bullish", "gap_size": bar.low - two_back.high,
                                   "three_candle_confirmed": True},
                                  two_back.high, two_back.high, cfg, (two_back.high, bar.low))
                if item: candidates.append(item)
            if bar.high < two_back.low:
                components = {"structure": 15, "liquidity": 12, "candle": candle_score,
                              "volume": volume_score, "price_action": 12, "regime": 0, "execution": 0}
                item = _candidate(bar, "fvg_continuation", "bearish", components,
                                  {"fvg": "bearish", "gap_size": two_back.low - bar.high,
                                   "three_candle_confirmed": True},
                                  two_back.low, two_back.low, cfg, (bar.high, two_back.low))
                if item: candidates.append(item)

        if bar.close > prior_high:
            components = {"structure": 20, "liquidity": 8, "candle": candle_score,
                          "volume": volume_score, "price_action": 12, "regime": 0, "execution": 0}
            item = _candidate(bar, "bos_continuation", "bullish", components,
                              {"structure_break": "bullish_bos", "close_beyond_prior_high": True},
                              prior_high, prior_low, cfg)
            if item: candidates.append(item)
        if bar.close < prior_low:
            components = {"structure": 20, "liquidity": 8, "candle": candle_score,
                          "volume": volume_score, "price_action": 12, "regime": 0, "execution": 0}
            item = _candidate(bar, "bos_continuation", "bearish", components,
                              {"structure_break": "bearish_bos", "close_beyond_prior_low": True},
                              prior_low, prior_high, cfg)
            if item: candidates.append(item)

        if displacement and bullish and bar.close > data[i - 1].high:
            components = {"structure": 15, "liquidity": 10, "candle": 15,
                          "volume": volume_score, "price_action": 14, "regime": 0, "execution": 0}
            item = _candidate(bar, "cisd_displacement_proxy", "bullish", components,
                              {"cisd_proxy": "bullish_delivery_shift", "displacement_atr": body / atr},
                              data[i - 1].high, bar.low, cfg)
            if item: candidates.append(item)
        if displacement and bearish and bar.close < data[i - 1].low:
            components = {"structure": 15, "liquidity": 10, "candle": 15,
                          "volume": volume_score, "price_action": 14, "regime": 0, "execution": 0}
            item = _candidate(bar, "cisd_displacement_proxy", "bearish", components,
                              {"cisd_proxy": "bearish_delivery_shift", "displacement_atr": body / atr},
                              data[i - 1].low, bar.high, cfg)
            if item: candidates.append(item)

    unique = {candidate.setup_id: candidate for candidate in candidates}
    return sorted(unique.values(), key=lambda x: (x.detected_at, x.setup_type, x.direction))
