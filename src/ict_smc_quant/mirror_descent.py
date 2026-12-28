"""Shadow-only online expert weighting on a probability simplex."""
from math import exp, log, isfinite, fsum

def update(weights, losses, *, eta=.1, exploration=.01, clip=1.0):
    w=list(weights); g=list(losses)
    if not w or len(w)!=len(g) or not all(isfinite(x) and x>0 for x in w):
        raise ValueError("positive aligned weights required")
    if not all(isfinite(x) for x in g) or not (0<eta<=1 and 0<=exploration<1 and 0<clip<=100):
        raise ValueError("invalid optimizer inputs")
    total=fsum(w)
    logits=[log(x/total)-eta*max(-clip,min(clip,y)) for x,y in zip(w,g)]
    m=max(logits); z=[exp(x-m) for x in logits]; s=fsum(z)
    return [(1-exploration)*x/s+exploration/len(w) for x in z]

def replay(loss_rows, *, eta=.1, exploration=.01):
    """Score each resolved round using weights fixed before its observation."""
    rows=[list(r) for r in loss_rows]
    if not rows or not rows[0]: raise ValueError("empty replay")
    n=len(rows[0]); w=[1/n]*n; history=[]; cumulative=[0.0]*n; loss=0.
    for row in rows:
        next_w=update(w,row,eta=eta,exploration=exploration)
        loss+=fsum(x*y for x,y in zip(w,row))
        cumulative=[x+y for x,y in zip(cumulative,row)]
        history.append(dict(weights_before=w,weights_after=next_w,cumulative_loss=loss))
        w=next_w
    return dict(weights=w,history=history,regret=loss-min(cumulative),
                execution_authorized=False)


# Resolved forecast histories, not yet realized forecasts, are the only
# admissible observations for correlation and adaptive weighting.
from dataclasses import dataclass
from datetime import datetime, timedelta
from statistics import mean
from itertools import islice
from math import sqrt

@dataclass(frozen=True, slots=True)
class ResolvedForecastRound:
    instrument: str
    venue: str
    side: str
    horizon_bars: int
    issued_at: datetime
    outcome_available_at: datetime
    predictions: tuple[tuple[str, str, float], ...]  # model id, version, gross bps
    realized_gross_bps: float

def _rank_unit(values):
    # Average ranks handle ties; a constant stream has no measurable IC.
    order=sorted(range(len(values)),key=lambda i:values[i])
    ranks=[0.]*len(values);i=0
    while i<len(order):
        j=i+1
        while j<len(order) and values[order[j]]==values[order[i]]:j+=1
        for k in order[i:j]:ranks[k]=(i+j-1)/2
        i=j
    center=mean(ranks);v=[x-center for x in ranks]
    norm=sqrt(fsum(x*x for x in v))
    return [x/norm for x in v] if norm else None

def _prediction_map(predictions):
    if not 1<=len(predictions)<=128:raise ValueError("bounded model pool required")
    out={}
    for mid,version,value in predictions:
        if (not isinstance(mid,str) or not mid.strip() or not isinstance(version,str) or not version.strip()
            or (mid,version) in out or type(value) not in (int,float) or not isfinite(value) or abs(value)>1e6):
            raise ValueError("invalid model pool prediction")
        out[mid,version]=value
    if len({k[0] for k in out})!=len(out):raise ValueError("duplicate model identity")
    return out

def model_pool_review(rows, current, *, instrument, venue, side, horizon_bars, as_of):
    """Past-only clustering and prequential Hedge comparison; never sizes trades.

    128 model streams max, 512 nonoverlapping resolved observations. Select
    cluster representatives on first half only; score second half before each
    update. Same exact model versions, symbol, venue, direction and horizon.
    No inference of independent alpha or calibrated probability.
    """
    if (as_of.utcoffset()!=timedelta(0) or not instrument or not venue or side not in ("buy","sell")
            or type(horizon_bars) is not int or horizon_bars<1):
        raise ValueError("invalid pool scope")
    cp=_prediction_map(current)
    ids=sorted(cp)
    rows=list(islice(rows,513))
    if len(rows)>512:raise ValueError("model pool history limit")
    previous=None;matrix=[];outcomes=[]
    for r in rows:
        if (type(r) is not ResolvedForecastRound or
                (r.instrument,r.venue,r.side,r.horizon_bars)!=(instrument,venue,side,horizon_bars) or
                r.issued_at.utcoffset()!=timedelta(0) or r.outcome_available_at.utcoffset()!=timedelta(0) or
                not r.issued_at<r.outcome_available_at<as_of or
                (previous is not None and r.issued_at<previous) or
                type(r.realized_gross_bps) not in (int,float) or not isfinite(r.realized_gross_bps)):
            raise ValueError("unresolved, overlapping or mis-scoped history")
        p=_prediction_map(r.predictions)
        if set(p)!=set(ids):raise ValueError("model version or member mismatch")
        matrix.append([p[k] for k in ids]);outcomes.append(r.realized_gross_bps)
        previous=r.outcome_available_at
    base=dict(input_models=len(ids),resolved_rounds=len(rows),execution_authorized=False,promotion_allowed=False)
    if len(rows)<60:
        return dict(base,status="insufficient_resolved_history",representatives=[])
    n=len(rows)//2
    cols=list(zip(*matrix[:n]));yr=_rank_unit(outcomes[:n])
    norms=[_rank_unit(c) for c in cols]
    if yr is None:
        return dict(base,status="constant_outcomes",representatives=[])
    valid=[i for i,z in enumerate(norms) if z is not None]
    if not valid:
        return dict(base,status="constant_predictions",representatives=[])
    # Correlation connected components, including inverse duplicates. Not
    # Ward clustering on a non-Euclidean or missing-value distance matrix.
    parent={i:i for i in valid}
    def root(i):
        while parent[i]!=i:i=parent[i]
        return i
    for a,i in enumerate(valid):
        for j in valid[a+1:]:
            if abs(fsum(x*y for x,y in zip(norms[i],norms[j])))>=.90:
                parent[root(j)]=root(i)
    groups={}
    for i in valid:groups.setdefault(root(i),[]).append(i)
    ic={i:fsum(x*y for x,y in zip(norms[i],yr)) for i in valid}
    reps=[min(g,key=lambda i:(-ic[i],mean(abs(v-y) for v,y in zip(cols[i],outcomes[:n])),ids[i]))
          for g in groups.values()]
    reps=sorted(i for i in reps if ic[i]>0)
    if not reps:
        return dict(base,status="no_positive_training_ic",representatives=[],clusters=len(groups))
    w=[1/len(reps)]*len(reps);loss=equal_loss=0.
    for x,y in zip(matrix[n:],outcomes[n:]):
        # Predictor weights fixed before observing this outcome.
        loss+=abs(fsum(wj*x[i] for wj,i in zip(w,reps))-y)
        equal_loss+=abs(mean(x)-y)
        # Fixed bounded absolute error; no sizing based on model errors.
        w=update(w,[min(1.,abs(x[i]-y)/20.) for i in reps],eta=.15,exploration=.03)
    current_vals=[cp[ids[i]] for i in reps]
    mu=fsum(wj*x for wj,x in zip(w,current_vals))
    dispersion=sqrt(fsum(wj*(x-mu)**2 for wj,x in zip(w,current_vals)))
    outside=[ids[i][0] for i in reps if not min(cols[i])<=cp[ids[i]]<=max(cols[i])]
    return dict(base,status="advisory_review" if loss<equal_loss and not outside else "advisory_unqualified",
                selection_rows=n,evaluation_rows=len(rows)-n,clusters=len(groups),constant_streams=len(ids)-len(valid),
                representatives=[dict(model_id=ids[i][0],version=ids[i][1],train_spearman_ic=ic[i],
                                      weight=wj) for i,wj in zip(reps,w)],
                prequential_mae_bps=loss/(len(rows)-n),equal_pool_mae_bps=equal_loss/(len(rows)-n),
                weighted_gross_bps=mu,disagreement_bps=dispersion,
                outside_training_prediction_range=outside,
                range_check_is_not_feature_drift_detection=True,independence_not_established=True)
