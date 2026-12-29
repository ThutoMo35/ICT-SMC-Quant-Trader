"""Causal, context-scoped shadow learning; never authorizes execution."""
from dataclasses import dataclass
from datetime import datetime, timezone
from math import isfinite, exp, sqrt, fsum
from collections import defaultdict

@dataclass(frozen=True)
class Outcome:
    observation_id: str
    strategy: str
    instrument: str
    regime: str
    issued_at: datetime
    resolved_at: datetime
    net_return: float
    venue: str = 'unspecified'
    timeframe: str = 'unspecified'
    model_version: str = 'unspecified'
    setup_type: str = 'unspecified'
    side: str = 'unspecified'
    horizon_bars: int = 0
    strategy_version: str = "unspecified"
    configuration_id: str = "unspecified"
    evidence_mode: str = "UNSPECIFIED"
    session: str = "unspecified"
    cohort_id: str = "UNSPECIFIED"
    account_scope: str = "unspecified"
    decision_receipt_id: str | None = None

def learn(outcomes, as_of, half_life_days=30, minimum=30, shrinkage=20):
    if as_of.utcoffset() is None or not isfinite(half_life_days) or half_life_days<=0 or minimum<2 or not isfinite(shrinkage) or shrinkage<=0:
        raise ValueError("invalid configuration")
    groups=defaultdict(list)
    seen=set()
    for o in outcomes:
        if o.issued_at.utcoffset() is None or o.resolved_at.utcoffset() is None or o.resolved_at<=o.issued_at or not isfinite(o.net_return):
            raise ValueError("invalid outcome")
        if o.resolved_at>as_of: continue
        if not o.observation_id or o.observation_id in seen: raise ValueError("duplicate or missing observation")
        seen.add(o.observation_id)
        groups[(o.strategy,o.instrument,o.regime,o.venue,o.timeframe,o.model_version,o.setup_type,o.side,o.horizon_bars,
                o.strategy_version,o.configuration_id,o.evidence_mode,o.session,o.cohort_id,o.account_scope)].append(o)
    result=[]
    for key, observations in sorted(groups.items()):
        days=defaultdict(list)
        for o in observations:
            days[o.resolved_at.astimezone(timezone.utc).date()].append(o)
        rows=[]
        curve=[]
        for day, members in sorted(days.items()):
            r=fsum(o.net_return for o in members)/len(members)
            # One unit per UTC day, not one per correlated intra-day trade.
            end=max(o.resolved_at for o in members)
            w=exp(-0.6931471805599453*(as_of-end).total_seconds()/86400/half_life_days)
            rows.append((w,r))
            curve.append(dict(day=day.isoformat(),trades=len(members),mean_net_return=r))
        sw=fsum(w for w,r in rows); sw2=fsum(w*w for w,r in rows)
        ess=sw*sw/sw2 if sw2 else 0
        mean=fsum(w*r for w,r in rows)/sw if sw else 0
        score=fsum(w*r for w,r in rows)/(sw+shrinkage)
        variance=fsum(w*(r-mean)**2 for w,r in rows)/sw if sw else 0
        # Descriptive conservative dispersion penalty, not a calibrated CI:
        # serial dependence between UTC days can remain.
        lower=score-2*sqrt(variance/max(ess,1))
        status=("insufficient_data" if ess<minimum or sw<minimum else
                "nonpositive_edge" if score<=0 else
                "uncertain_edge" if lower<=0 else "shadow_candidate")
        result.append(dict(strategy=key[0],instrument=key[1],regime=key[2],venue=key[3],timeframe=key[4],model_version=key[5],
            setup_type=key[6],side=key[7],horizon_bars=key[8],
            strategy_version=key[9],configuration_id=key[10],evidence_mode=key[11],session=key[12],
            cohort_id=key[13],account_scope=key[14],n=len(observations),day_blocks=len(rows),effective_n=ess,
            shrunk_net_return=score,conservative_net_return=lower,status=status,
            recent_learning_curve=curve[-30:],execution_authorized=False))
    return dict(as_of=as_of.isoformat(),version="daily-block-decay-shrinkage-v4",groups=result,execution_authorized=False)
