"""Executable research snapshot; no execution authority or broker access."""
from datetime import timedelta
from math import isfinite
from .scanner import scan_bars
from .regime_shocks import classify
from .structure_context import structure, safe_top_down_context
from .strategy_overlay import map_overlays
from .entry_context import entry_context, momentum
from .reversal_features import features
from .consolidation_patterns import detect
from .cup_patterns import detect_cups
from .internal_intelligence import shadow_assessment
from .continuous_learning import learn
from .cross_strategy_inference import Evidence
from .temporal import session_schedule
from .session_matrix import channel_signals

def assess(bars, *, as_of, estimates=(), observations=(), outcomes=(), cost_bps=6, higher_timeframes=None, advisory=()):
    b=list(bars)
    step=timedelta(minutes=15)
    if not b or as_of.utcoffset() is None:
        raise ValueError("missing causal context")
    key=(b[0].instrument,b[0].venue,b[0].timeframe)
    for x in b:
        if ((x.instrument,x.venue,x.timeframe)!=key or not x.is_closed
            or x.timestamp.utcoffset() is None or x.timestamp+step>as_of
            or x.received_at.utcoffset() is None or x.received_at>as_of
            or not all(isfinite(v) for v in (x.open,x.high,x.low,x.close))
            or not 0<x.low<=min(x.open,x.close)<=max(x.open,x.close)<=x.high):
            raise ValueError("invalid or unavailable bar")
    if any(y.timestamp-x.timestamp!=step for x,y in zip(b,b[1:])):
        raise ValueError("noncontiguous history")
    if str(key[2]).lower() not in ("15m","m15"):
        raise ValueError("15 minute series required")
    stamp=max(max(x.received_at,x.timestamp+step) for x in b)
    candidates=scan_bars(b)
    evidence=[Evidence(c.setup_id,"ict_smc",c.setup_id,key[0],key[1],1 if c.direction=='bullish' else -1,stamp)
              for c in candidates if c.detected_at==b[-1].timestamp]
    overlay=map_overlays(b)
    zones=entry_context(b,as_of=as_of)
    reversal=features(b)
    mom=momentum(b)
    channel=channel_signals(b)
    last_channel=channel[-1] if channel else None
    if last_channel:last_channel={**last_channel,"timestamp":last_channel["timestamp"].isoformat()}
    geometry=detect(b)
    cups=detect_cups(b)
    result=shadow_assessment(events=[*evidence,*advisory],closes=[x.close for x in b],
        estimates=estimates,observations=observations,as_of=as_of,
        instrument=key[0],venue=key[1],cost_bps=cost_bps)
    return dict(available_at=stamp.isoformat(),assessment=result,
        technical=dict(top_down=safe_top_down_context(b,as_of=as_of,higher_timeframes=higher_timeframes),session_context=session_schedule(as_of),regime_shocks=classify(b,as_of=as_of),overlays=overlay,zones=zones,reversal=reversal,momentum=mom,keltner_pretzel=last_channel,
                       consolidation=geometry,cups=cups,structure=structure(b,as_of=as_of)),
        learning=learn(outcomes,as_of),execution_authorized=False)
