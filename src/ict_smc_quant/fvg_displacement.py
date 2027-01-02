"""Research-only causal FVG displacement evidence, not a signal or order route."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from math import isfinite
from typing import Iterable

from .contracts import MarketBar
from .portable_structure import StructureObservation, contiguous_m15_segments, observe_structure
from .scanner import _true_ranges

POLICY = "m15_fvg_directional_displacement_reference_v1"
ATR_PERIOD = 14
MIN_BODY_ATR = .8


@dataclass(frozen=True, slots=True)
class CandleDisplacement:
    reference_at: datetime
    atr: float | None
    signed_body: float
    ratio: float | None
    qualifies: bool


@dataclass(frozen=True, slots=True)
class FVGDisplacementAssessment:
    geometry: StructureObservation
    third: CandleDisplacement
    middle: CandleDisplacement
    policy: str = POLICY
    execution_authorized: bool = False


def _displacement(segment, ranges, index, direction):
    bar = segment[index]
    signed = (bar.close-bar.open)*(1 if direction=="bullish" else -1)
    # Last 14 true ranges ending at the reference candle; prior close is
    # from the same contiguous series. No third candle in middle ATR.
    window = ranges[index-ATR_PERIOD+1:index+1]
    atr = sum(window)/ATR_PERIOD if len(window)==ATR_PERIOD else None
    if atr is None or not isfinite(atr) or atr<=0 or not isfinite(signed):
        return CandleDisplacement(bar.timestamp,None,signed,None,False)
    ratio = signed/atr
    if not isfinite(ratio):
        return CandleDisplacement(bar.timestamp,atr,signed,None,False)
    return CandleDisplacement(bar.timestamp,atr,signed,ratio,
                              signed>=MIN_BODY_ATR*atr)


def assess_fvg_displacement(bars: Iterable[MarketBar]) -> tuple[FVGDisplacementAssessment,...]:
    """Compare fixed directional ATR14 body checks on a confirmed gap.

    Both hypotheses use identical geometry, timeframe, ATR period,
    threshold, direction and receipt boundary. Only reference index
    differs. Eligibility of the original scanner remains untouched.
    """
    out=[]
    for segment in contiguous_m15_segments(bars):
        ranges=_true_ranges(list(segment))
        indices={b.timestamp:i for i,b in enumerate(segment)}
        for geometry in observe_structure(segment):
            if geometry.pattern!="fvg_continuation":
                continue
            i=indices[geometry.detected_at]
            out.append(FVGDisplacementAssessment(geometry,
                _displacement(segment,ranges,i,geometry.direction),
                _displacement(segment,ranges,i-1,geometry.direction)))
    return tuple(out)
