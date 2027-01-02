"""Shadow-only online expert weighting on a probability simplex."""
from math import exp, log, isfinite, fsum
from .sequence_intelligence import normalized_entropy
from .signal_metrics import forecast_error_breadth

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
    return dict(weights=w,history=history,regret=loss-min(cumulative),final_weight_entropy=normalized_entropy(w),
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
    breadth=dict(status="insufficient_resolved_history",selection_all=None,evaluation_all=None,
                 selection_selected=None,evaluation_selected=None,
                 sample_basis="same-scope nonoverlapping resolved gross forecast errors, not realized net returns",
                 model_columns=[dict(model_id=k[0],version=k[1]) for k in ids],
                 selection_uses_evaluation=False,execution_authorized=False,promotion_allowed=False)
    base=dict(input_models=len(ids),resolved_rounds=len(rows),execution_authorized=False,promotion_allowed=False,
              forecast_error_breadth=breadth)
    if len(rows)<60:
        return dict(base,status="insufficient_resolved_history",representatives=[])
    n=len(rows)//2
    def error_review(start,stop,indices):
        return forecast_error_breadth([[matrix[t][i]-outcomes[t] for i in indices]
                                       for t in range(start,stop)])
    # Report dependence separately on the selection and evaluation segments;
    # never let evaluation dependence change representative selection.
    breadth.update(status="descriptive_only",
        selection_all=error_review(0,n,range(len(ids))),
        evaluation_all=error_review(n,len(rows),range(len(ids))),
        selection_last_known_at=rows[n-1].outcome_available_at.isoformat(),
        evaluation_first_issued_at=rows[n].issued_at.isoformat())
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
    breadth.update(selection_selected=error_review(0,n,reps),
                   evaluation_selected=error_review(n,len(rows),reps),
                   representative_columns=[dict(model_id=ids[i][0],version=ids[i][1]) for i in reps])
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
                weighted_gross_bps=mu,disagreement_bps=dispersion,weight_concentration_entropy=normalized_entropy(w),
                outside_training_prediction_range=outside,
                range_check_is_not_feature_drift_detection=True,independence_not_established=True)


# Contextual full-information EXIT research (not a live bandit/router). The
# supplied style outcomes are paired counterfactual quote-replay receipts;
# actual broker fills are not implied by any shadow result.
from .exit_research import realized_r
from hashlib import sha256
import json

EXIT_ARMS = ("skip", "2R_be", "1.5R", "3R_be", "trail", "half_0.5R_2R")
EXIT_CONTEXTS = tuple(
    (regime, bias, volatility)
    for regime in ("trend", "range", "neutral")
    for bias in ("with", "against")
    for volatility in ("hivol", "lovol")
)


def _finite_number(value):
    return type(value) in (float, int) and isfinite(value)


def _is_digest(value):
    return isinstance(value, str) and len(value) == 64 and all(c in "0123456789abcdef" for c in value)


def _is_utc(value):
    return isinstance(value, datetime) and value.utcoffset() == timedelta(0)


@dataclass(frozen=True, slots=True)
class ExitContextEvidence:
    vr: float
    htf_aligned: int
    atr_pct: float
    available_at: datetime
    source_digest: str
    validated: bool


def exit_context_label(evidence: ExitContextEvidence):
    """Point-in-time 3 x 2 x 2 categories; missing values never get defaults.

    ATR percentage is in percentage points (.6 means 0.6%, not 60%).
    HTF alignment is explicitly -1, 0 or +1. Neutral alignment is assigned
    to 'against' as in the source specification, not silently imputed.
    """
    if (type(evidence) is not ExitContextEvidence or evidence.validated is not True
            or not _is_digest(evidence.source_digest) or not _is_utc(evidence.available_at)
            or not _finite_number(evidence.vr) or evidence.vr <= 0
            or type(evidence.htf_aligned) is not int or evidence.htf_aligned not in (-1, 0, 1)
            or not _finite_number(evidence.atr_pct) or evidence.atr_pct < 0):
        raise ValueError("explicit validated contextual evidence required")
    vr = evidence.vr
    return ("trend" if vr > 1.05 else "range" if vr < .95 else "neutral",
            "with" if evidence.htf_aligned > 0 else "against",
            "hivol" if evidence.atr_pct > .6 else "lovol")


@dataclass(frozen=True, slots=True)
class ContextExitFill:
    fraction: float
    price: float
    at: datetime


@dataclass(frozen=True, slots=True)
class ContextExitReward:
    arm: str
    entry_id: str
    fills: tuple[ContextExitFill, ...]
    # Costs per original position unit, not R; exclude friction already
    # embedded in executable prices to avoid double-counting bid/ask spread.
    total_cost: float
    all_costs_complete: bool
    known_at: datetime
    evidence_digest: str
    # This is a paired quote-replay study with externally verified source and
    # cost evidence, not actual fills of every counterfactual arm. The flag
    # cannot independently authenticate the source; audit upstream receipts.
    quote_replay_verified: bool
    costs_verified: bool


@dataclass(frozen=True, slots=True)
class ContextExitRound:
    round_id: str
    instrument: str
    venue: str
    timeframe: str
    model_version: str
    decision_at: datetime
    context: ExitContextEvidence
    entry_id: str
    entry_at: datetime
    entry_price: float
    initial_stop: float
    direction: int
    entry_evidence_digest: str
    rewards: tuple[ContextExitReward, ...]
    receipt_digest: str


def context_exit_receipt_digest(row: ContextExitRound):
    """Canonical content hash for immutable receipt integrity, not authentication."""
    from dataclasses import asdict
    values = asdict(row)
    values.pop("receipt_digest")
    payload = json.dumps(values, sort_keys=True, separators=(",", ":"),
                         default=lambda t: t.isoformat() if _is_utc(t) else str(t),
                         allow_nan=False)
    return sha256(payload.encode()).hexdigest()


def _exit_round_values(row, scope, as_of, prior_known):
    if (type(row) is not ContextExitRound
            or (row.instrument, row.venue, row.timeframe, row.model_version) != scope
            or not isinstance(row.round_id, str) or not row.round_id.strip()
            or not isinstance(row.entry_id, str) or not row.entry_id.strip()
            or not _is_digest(row.entry_evidence_digest)
            or not _is_utc(row.decision_at) or not _is_utc(row.entry_at)
            or not row.decision_at < row.entry_at < as_of
            or (prior_known is not None and not prior_known < row.decision_at)
            or type(row.direction) is not int or row.direction not in (-1, 1)
            or not _finite_number(row.entry_price) or not _finite_number(row.initial_stop)
            or min(row.entry_price, row.initial_stop) <= 0
            or row.direction * (row.entry_price - row.initial_stop) <= 0):
        raise ValueError("invalid or overlapping scoped common entry")
    label = exit_context_label(row.context)
    if row.context.available_at > row.decision_at:
        raise ValueError("context was not known at decision")
    if not isinstance(row.rewards, tuple) or len(row.rewards) != len(EXIT_ARMS)-1:
        raise ValueError("all counterfactual exit styles must be resolved together")
    rewards = {"skip": 0.0}
    known = row.entry_at
    for item in row.rewards:
        if (type(item) is not ContextExitReward or not isinstance(item.arm, str)
                or item.arm not in EXIT_ARMS[1:] or item.arm in rewards
                or item.entry_id != row.entry_id
                or not isinstance(item.fills, tuple) or not 1 <= len(item.fills) <= 16
                or not _finite_number(item.total_cost) or item.total_cost < 0
                or item.all_costs_complete is not True
                or item.costs_verified is not True
                or item.quote_replay_verified is not True
                or not _is_digest(item.evidence_digest)
                or not _is_utc(item.known_at) or not row.entry_at < item.known_at < as_of):
            raise ValueError("incomplete counterfactual reward or missing cost evidence")
        entries = []
        previous = row.entry_at
        for fill in item.fills:
            if (type(fill) is not ContextExitFill or not _is_utc(fill.at)
                    or not previous < fill.at < item.known_at
                    or not _finite_number(fill.fraction) or not _finite_number(fill.price)):
                raise ValueError("invalid exit fill chronology or value")
            previous = fill.at
            entries.append((fill.fraction, fill.price))
        # Existing calculation validates positive fractions/prices, exact full
        # position resolution, direction, common initial risk and actual costs.
        value = realized_r(row.entry_price, row.initial_stop, row.direction,
                           entries, item.total_cost)
        if not isfinite(value) or abs(value) > 1e6:
            raise ValueError("invalid net-R")
        rewards[item.arm] = value
        known = max(known, item.known_at)
    if not _is_digest(row.receipt_digest) or row.receipt_digest != context_exit_receipt_digest(row):
        raise ValueError("round content receipt digest mismatch")
    return label, rewards, known


def contextual_exit_review(rows, *, instrument, venue, timeframe, model_version,
                           as_of, minimum=30, eta=.1):
    """Deterministic, prequential full-information exit reward diagnostics.

    Require a complete paired receipt for every reviewed opportunity; no
    dropping rows because a future fill is unavailable or one style lost.
    This is only conditional research on an already validated COMMON entry.
    Skip is zero, not a fabricated fill. Incomplete/unresolved orders or
    entry selection/skip coverage cannot be repaired by this review.
    Predecision weights and conservative past scores determine shadow
    selection; all five resolved net-R counterfactuals update weights only
    after every style's final knowledge time. Zero exploration. Equity and
    sizing are not modeled. Counters are cumulative net-R, not account P&L.
    A caller must keep validation separate from hyperparameter selection.
    """
    scope = (instrument, venue, timeframe, model_version)
    if (not _is_utc(as_of) or any(not isinstance(x, str) or not x.strip() for x in scope)
            or type(minimum) is not int or not 2 <= minimum <= 512
            or not _finite_number(eta) or not 0 < eta <= 1):
        raise ValueError("invalid exit review configuration")
    rows = list(islice(rows, 4097))
    if len(rows) > 4096:
        raise ValueError("bounded exit review history required")
    states = {label: dict(weights=[1/len(EXIT_ARMS)]*len(EXIT_ARMS),
                          returns={a:[] for a in EXIT_ARMS}, selected=[])
              for label in EXIT_CONTEXTS}
    history = []
    seen, entries = set(), set()
    prior_known = None
    for row in rows:
        label, rewards, known = _exit_round_values(row, scope, as_of, prior_known)
        if row.round_id in seen or row.entry_id in entries:
            raise ValueError("duplicate round or common entry")
        seen.add(row.round_id)
        entries.add(row.entry_id)
        state = states[label]
        # Past-only selection. Conservative dispersion penalty is descriptive,
        # not a calibrated IID confidence bound; same-day serial dependence
        # can remain. Insufficient or nonpositive evidence always skips.
        weights_before = list(state["weights"])
        count = len(state["selected"])
        lower = {}
        for arm, prior in state["returns"].items():
            if len(prior) >= minimum:
                avg = mean(prior)
                var = mean((v-avg)**2 for v in prior)
                lower[arm] = avg-2*sqrt(var/len(prior))
        eligible = [a for a in EXIT_ARMS[1:] if lower.get(a,0.) > 0]
        # The skip arm is always admissible and wins ties. Even a previously
        # positively scored style cannot be selected via randomized exploration.
        choice = max(["skip"]+eligible, key=lambda a:weights_before[EXIT_ARMS.index(a)])
        earned = rewards[choice]
        state["selected"].append(earned)
        for arm, value in rewards.items():
            state["returns"][arm].append(value)
        # Matured updates only. Clip large R outliers in the optimizer; raw
        # diagnostic cumulative net-R remains un-clipped and auditable.
        state["weights"] = update([max(v, 1e-15) for v in weights_before], [-rewards[a] for a in EXIT_ARMS],
                                  eta=eta, exploration=0., clip=10.)
        history.append(dict(round_id=row.round_id, decision_at=row.decision_at.isoformat(),
                            outcome_known_at=known.isoformat(), context=label,
                            prior_context_rounds=count, arm=choice, net_r=earned,
                            weights_before=dict(zip(EXIT_ARMS,weights_before)),
                            weights_after=dict(zip(EXIT_ARMS,state["weights"])),
                            execution_authorized=False))
        prior_known = known
    contexts = []
    for label, state in states.items():
        count = len(state["selected"])
        if not count:
            continue
        by_arm = {a:fsum(v) for a,v in state["returns"].items()}
        selected = fsum(state["selected"])
        contexts.append(dict(context=label, resolved_rounds=count,
                             selected_cumulative_net_r=selected,
                             fixed_arm_cumulative_net_r=by_arm,
                             hindsight_regret=max(by_arm.values())-selected,
                             weights=dict(zip(EXIT_ARMS,state["weights"]))))
    return dict(as_of=as_of.isoformat(), arms=EXIT_ARMS, context_labels=EXIT_CONTEXTS,
                rounds=len(rows), history=history, contexts=contexts,
                selected_cumulative_net_r=fsum(x["net_r"] for x in history),
                skipped_rounds=sum(x["arm"]=="skip" for x in history),
                baseline_skip_net_r=0.0, exploration=0.0, research_only=True,
                conditional_common_entry_study=True, actual_broker_fills=False,
                fill_availability_bias_not_resolved=True,
                execution_authorized=False, promotion_allowed=False)
