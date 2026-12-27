"""Shadow learning only; never authorizes execution."""
from dataclasses import dataclass
from datetime import datetime
from math import isfinite, exp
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
        w=exp(-0.6931471805599453*(as_of-o.resolved_at).total_seconds()/86400/half_life_days)
        groups[(o.strategy,o.instrument,o.regime,o.venue,o.timeframe,o.model_version)].append((w,o.net_return))
    result=[]
    for key, rows in sorted(groups.items()):
        sw=sum(w for w,r in rows); sw2=sum(w*w for w,r in rows)
        ess=sw*sw/sw2 if sw2 else 0
        score=sum(w*r for w,r in rows)/(sw+shrinkage)
        result.append(dict(strategy=key[0],instrument=key[1],regime=key[2],venue=key[3],timeframe=key[4],model_version=key[5],n=len(rows),effective_n=ess,
            shrunk_net_return=score,status=("insufficient_data" if ess<minimum or sw<minimum else "nonpositive_edge" if score<=0 else "shadow_candidate"),
            execution_authorized=False))
    return dict(as_of=as_of.isoformat(),version="decay-shrinkage-v2",groups=result,execution_authorized=False)
