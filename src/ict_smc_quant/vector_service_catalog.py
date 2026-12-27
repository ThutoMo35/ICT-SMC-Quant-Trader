"""Dynamic service ranking over fixed public capability vocabulary.
No arbitrary text, credential values, environment names or account IDs are indexed.
"""
from math import sqrt
CAPABILITIES=("market_data","account_read","inference")
def rank_services(broker, requested):
    requested=frozenset(requested)
    if not requested or not requested <= set(CAPABILITIES):
        raise ValueError("unknown capability")
    q=tuple(int(c in requested) for c in CAPABILITIES)
    results=[]
    for row in broker.metadata():
        v=tuple(int(c in row["scopes"]) for c in CAPABILITIES)
        score=sum(a*b for a,b in zip(q,v))/(sqrt(sum(q))*sqrt(sum(v)))
        if score:
            results.append(dict(provider=row["provider"],score=score,scopes=row["scopes"],execution_authorized=False))
    return sorted(results,key=lambda x:(-x["score"],x["provider"]))
