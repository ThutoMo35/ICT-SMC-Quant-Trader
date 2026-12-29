"""Small, causal nearest-neighbour index for shadow diagnostics only."""
from collections import deque
from dataclasses import dataclass
from datetime import datetime
from math import dist, fsum, isfinite

from .continuous_learning import Outcome


@dataclass(frozen=True, slots=True)
class SetupContext:
    instrument: str
    venue: str
    timeframe: str
    version: str
    side: str
    horizon_bars: int
    setup_type: str
    regime: str
    strategy: str = "ict_smc"
    strategy_version: str = "unspecified"
    configuration_id: str = "unspecified"
    evidence_mode: str = "UNSPECIFIED"
    session: str = "unspecified"
    cohort_id: str = "UNSPECIFIED"
    account_scope: str = "unspecified"

    @classmethod
    def from_setup(cls, candidate, regime, version, horizon_bars, **identity):
        side = "buy" if candidate.direction == "bullish" else "sell"
        return cls(candidate.instrument, candidate.venue, "15m", version, side,
                   horizon_bars, candidate.setup_type, regime, **identity)


@dataclass(frozen=True, slots=True)
class Case:
    context: SetupContext
    features: tuple[float, float, float]
    outcome: Outcome


def market_vector(diagnostic):
    """Unitless, trailing information. No labels or account data in the distance."""
    vector = (diagnostic["efficiency"], diagnostic["gap_atr"], diagnostic["jump_atr"])
    if not all(isfinite(x) for x in vector):
        raise ValueError("invalid market features")
    return vector


class CaseMemory:
    """Per-runtime, exact context filter followed by a bounded local k-NN search."""

    def __init__(self):
        self._buckets = {}

    def remember(self, context: SetupContext, vector, outcome: Outcome):
        if ((outcome.strategy,outcome.instrument,outcome.venue,outcome.timeframe,
                 outcome.regime,outcome.model_version,outcome.setup_type,outcome.side,outcome.horizon_bars,
                 outcome.strategy_version,outcome.configuration_id,outcome.evidence_mode,outcome.session,
                 outcome.cohort_id,outcome.account_scope) !=
                (context.strategy,context.instrument,context.venue,context.timeframe,
                 context.regime,context.version,context.setup_type,context.side,context.horizon_bars,
                 context.strategy_version,context.configuration_id,context.evidence_mode,context.session,
                 context.cohort_id,context.account_scope) or not outcome.observation_id or
                outcome.issued_at.utcoffset() is None or outcome.resolved_at.utcoffset() is None or
                outcome.issued_at >= outcome.resolved_at or not isfinite(outcome.net_return) or
                len(vector) != 3 or not all(isfinite(x) for x in vector)):
            raise ValueError("inconsistent case")
        rows = self._buckets.setdefault(context, deque(maxlen=128))
        if rows and outcome.resolved_at < rows[-1].outcome.resolved_at:
            raise ValueError("out of order outcome")
        if any(row.outcome.observation_id == outcome.observation_id for row in rows):
            raise ValueError("duplicate case")
        rows.append(Case(context, tuple(vector), outcome))

    def retrieve(self, context: SetupContext, vector, as_of: datetime):
        if as_of.utcoffset() is None or len(vector) != 3 or not all(isfinite(x) for x in vector):
            raise ValueError("invalid query")
        # The most recent observation wins equal-distance ties. Never rank on P&L.
        rows = (r for r in reversed(self._buckets.get(context, ()))
                if r.outcome.resolved_at < as_of)
        nearest = sorted(rows, key=lambda r: dist(r.features, vector))[:30]
        n = len(nearest)
        return {
            "status": "descriptive" if n == 30 else "insufficient_history",
            "observation_ids": [r.outcome.observation_id for r in nearest],
            "count": n,
            "positive": sum(r.outcome.net_return > 0 for r in nearest),
            "mean_return_bps": (fsum(r.outcome.net_return for r in nearest) / n * 10000
                                if n == 30 else None),
            "execution_authorized": False,
        }
