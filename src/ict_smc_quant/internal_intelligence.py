"""Internal research orchestration. Never grants execution authority."""
from dataclasses import dataclass
from datetime import datetime, timedelta
from math import isfinite
from .cross_strategy_inference import infer, paired_effect
from .strategy_registry import research_features

@dataclass(frozen=True, slots=True)
class ForecastScope:
    """Terms behind a side-relative gross return estimate for a paper proposal."""
    side: str
    entry: float
    stop: float
    target: float
    horizon_bars: int

    def __post_init__(self):
        if (self.side not in ("buy", "sell") or type(self.horizon_bars) is not int
                or self.horizon_bars < 1
                or not all(type(x) in (int, float) and isfinite(x) and x > 0
                           for x in (self.entry, self.stop, self.target))
                or not (self.stop < self.entry < self.target if self.side == "buy"
                        else self.target < self.entry < self.stop)):
            raise ValueError("invalid forecast scope")


@dataclass(frozen=True)
class ModelEstimate:
    model_id: str
    instrument: str
    venue: str
    available_at: datetime
    trained_through: datetime
    gross_bps: float
    uncertainty_bps: float
    version: str
    scope: ForecastScope | None = None

def shadow_assessment(*, events, closes, estimates, observations, as_of,
                      instrument, venue, cost_bps, max_age=timedelta(minutes=15)):
    if as_of.utcoffset() is None or not isfinite(cost_bps) or cost_bps<0 or max_age<=timedelta(0):
        raise ValueError("invalid assessment context")
    relevant=[e for e in events if e.instrument==instrument and e.venue==venue]
    links=infer([e for e in relevant if e.available_at.utcoffset() is not None
                 and as_of-max_age<=e.available_at<=as_of],as_of)
    features=research_features(closes)
    accepted={}
    for m in estimates:
        if (m.instrument,m.venue)!=(instrument,venue): continue
        if m.available_at.utcoffset() is None or m.trained_through.utcoffset() is None:
            raise ValueError("naive model timestamp")
        if not m.trained_through<m.available_at<=as_of or m.available_at<as_of-max_age:
            continue
        if not all(isfinite(v) for v in (m.gross_bps,m.uncertainty_bps)) or m.uncertainty_bps<0:
            raise ValueError("invalid estimate")
        if not m.model_id or not m.version or m.model_id in accepted:
            raise ValueError("invalid or duplicate model")
        accepted[m.model_id]=m.gross_bps-cost_bps-m.uncertainty_bps
    effect=paired_effect(observations,as_of)
    # Conservative diagnostic only; no unvalidated confidence amplification.
    lower=min(accepted.values()) if accepted else None
    conflict=any(x["relation"]=="conflict" for x in links)
    return {"mode":"shadow","instrument":instrument,"venue":venue,
            "as_of":as_of.isoformat(),"features":features,"links":links,
            "model_net_lower_bps":accepted,"conservative_net_bps":lower,
            "relationship_effect":effect,"conflict":conflict,
            "status":"review" if features and lower is not None and lower>0 and not conflict else "abstain",
            "execution_authorized":False,"user_interface":False}
