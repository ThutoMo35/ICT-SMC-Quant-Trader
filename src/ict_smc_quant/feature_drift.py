"""Label-free, frozen-reference feature distribution review; no auto training."""
from bisect import bisect_right
from dataclasses import dataclass, asdict
from datetime import datetime, timedelta
from hashlib import sha256
from itertools import islice
import json
from math import isfinite, log
from numbers import Real

VERSION = "training-reference-psi-v1"
MIN_OBSERVATIONS = 100
MAX_OBSERVATIONS = 50000
MAX_FEATURES = 64
PSI_REVIEW_THRESHOLD = .25  # fixed diagnostic heuristic, not a significance test
FLOOR = 1e-6


@dataclass(frozen=True, slots=True)
class FeatureObservation:
    available_at: datetime
    values: tuple[float, ...]


@dataclass(frozen=True, slots=True)
class FeatureReference:
    minimum: float
    maximum: float
    cuts: tuple[float, ...]
    counts: tuple[int, ...]


@dataclass(frozen=True, slots=True)
class TrainingReference:
    scope: str
    feature_names: tuple[str, ...]
    cutoff: datetime
    observations: int
    first_available: datetime
    last_available: datetime
    sample_sha256: str
    features: tuple[FeatureReference, ...]


def _utc(t):
    return isinstance(t, datetime) and t.utcoffset() == timedelta(0)


def _sha(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def _schema(names, scope):
    if isinstance(names, (str, bytes)):
        raise ValueError("feature names must be a sequence")
    try:
        names = tuple(names)
    except TypeError as exc:
        raise ValueError("feature names must be a sequence") from exc
    if (not isinstance(scope, str) or not 0 < len(scope.strip()) <= 256
            or not 1 <= len(names) <= MAX_FEATURES
            or any(not isinstance(n, str) or not 0 < len(n.strip()) <= 128 for n in names)
            or len(set(names)) != len(names)):
        raise ValueError("invalid feature drift scope or schema")
    return names


def _number(value):
    try:
        return isinstance(value, Real) and not isinstance(value, bool) and isfinite(value)
    except (TypeError, OverflowError):
        return False


def _sample(rows, dim, *, start=None, end):
    if not _utc(end) or start is not None and (not _utc(start) or not start < end):
        raise ValueError("invalid UTC feature window")
    data = list(islice(iter(rows), MAX_OBSERVATIONS + 1))
    if len(data) > MAX_OBSERVATIONS:
        raise ValueError("feature sample exceeds bounded limit")
    last = None
    for r in data:
        if (type(r) is not FeatureObservation or not _utc(r.available_at)
                or r.available_at >= end or start is not None and r.available_at < start
                or last is not None and r.available_at <= last
                or type(r.values) is not tuple or len(r.values) != dim
                or not all(_number(v) for v in r.values)):
            raise ValueError("invalid, misaligned or nonchronological feature observation")
        last = r.available_at
    return data


def _sample_digest(rows):
    return _sha([[r.available_at.isoformat(), [float(v) for v in r.values]] for r in rows])


def _counts(values, minimum, maximum, cuts):
    # Explicit support tails and a middle bin for constant input.
    counts = [0] * (len(cuts) + 3)
    for x in values:
        i = 0 if x < minimum else len(counts)-1 if x > maximum else 1+bisect_right(cuts, x)
        counts[i] += 1
    return tuple(counts)


def freeze_reference(rows, *, feature_names, scope, cutoff):
    """Reference edges and counts use exclusively observations before cutoff."""
    names = _schema(feature_names, scope)
    data = _sample(rows, len(names), end=cutoff)
    if len(data) < MIN_OBSERVATIONS:
        raise ValueError("insufficient training reference observations")
    n = len(data)
    features = []
    for column in zip(*(r.values for r in data)):
        ordered = sorted(float(v) for v in column)
        lo, hi = ordered[0], ordered[-1]
        # Low-cardinality inputs retain all observed levels; otherwise use
        # fixed deciles with collapsed duplicate cuts. The upper observed
        # level can be a cut; a binary feature must not collapse into one bin.
        levels=sorted(set(ordered))
        cuts = tuple(levels[1:]) if len(levels)<=10 else tuple(sorted({
            ordered[(n*i-1)//10] for i in range(1,10) if lo < ordered[(n*i-1)//10]}))
        features.append(FeatureReference(lo, hi, cuts, _counts(ordered, lo, hi, cuts)))
    return TrainingReference(scope, names, cutoff, n, data[0].available_at,
                             data[-1].available_at, _sample_digest(data), tuple(features))


def _reference_digest(reference):
    if type(reference) is not TrainingReference:
        raise ValueError("invalid frozen feature reference")
    names = _schema(reference.feature_names, reference.scope)
    if (not all(_utc(t) for t in (reference.first_available, reference.last_available, reference.cutoff))
            or not reference.first_available < reference.last_available < reference.cutoff
            or type(reference.observations) is not int or not MIN_OBSERVATIONS <= reference.observations <= MAX_OBSERVATIONS
            or not isinstance(reference.sample_sha256, str) or len(reference.sample_sha256) != 64
            or any(c not in "0123456789abcdef" for c in reference.sample_sha256)
            or len(reference.features) != len(names)):
        raise ValueError("invalid frozen training metadata")
    for f in reference.features:
        if (type(f) is not FeatureReference or not _number(f.minimum) or not _number(f.maximum)
                or f.minimum > f.maximum or len(f.cuts) > 9
                or any(not _number(v) or not f.minimum < v <= f.maximum for v in f.cuts)
                or tuple(sorted(set(f.cuts))) != f.cuts
                or len(f.counts) != len(f.cuts)+3
                or any(type(c) is not int or c < 0 for c in f.counts)
                or sum(f.counts) != reference.observations or f.counts[0] != 0 or f.counts[-1] != 0):
            raise ValueError("invalid frozen reference histogram")
    d=asdict(reference)
    for key in ("cutoff","first_available","last_available"):
        d[key]=d[key].isoformat()
    return _sha(d)


def _proportions(counts):
    total = sum(counts)
    p = [max(FLOOR, c/total) for c in counts]
    scale = sum(p)
    return [v/scale for v in p]


def review_reference(reference, rows, *, feature_names, scope, start, end):
    """Compare later unlabeled features without refitting bins or learning weights.

    Both windows must share the caller-declared schema and scope. A review flag
    identifies distribution change, not concept drift, a trading edge, or a
    statistically calibrated retraining trigger.
    """
    digest = _reference_digest(reference)
    names = _schema(feature_names, scope)
    if (reference.feature_names != names or reference.scope != scope
            or not _utc(start) or start < reference.cutoff):
        raise ValueError("feature scope, schema or reference cutoff mismatch")
    data = _sample(rows, len(names), start=start, end=end)
    base=dict(version=VERSION, scope=scope, feature_names=list(names),
        reference_sha256=digest, reference_sample_sha256=reference.sample_sha256,
        reference_observations=reference.observations, reference_cutoff=reference.cutoff.isoformat(),
        review_sample_sha256=_sample_digest(data), review_observations=len(data),
        review_start=start.isoformat(),review_end=end.isoformat(),
        psi_threshold=PSI_REVIEW_THRESHOLD,probability_floor=FLOOR,
        training_authorized=False,promotion_allowed=False,execution_authorized=False,
        significance_test=False)
    if len(data) < MIN_OBSERVATIONS:
        return dict(base,status="insufficient_review_sample",review_required=None,features=[])
    details=[]
    for name,f,column in zip(names,reference.features,zip(*(r.values for r in data))):
        counts=_counts(column,f.minimum,f.maximum,f.cuts)
        p,q=_proportions(f.counts),_proportions(counts)
        forward=max(0.,sum(a*log(a/b) for a,b in zip(p,q)))
        reverse=max(0.,sum(b*log(b/a) for a,b in zip(p,q)))
        psi=forward+reverse
        details.append(dict(feature=name,minimum=f.minimum,maximum=f.maximum,cuts=list(f.cuts),
            reference_counts=list(f.counts),review_counts=list(counts),
            psi=psi,kl_reference_to_review=forward,kl_review_to_reference=reverse,
            outside_reference_fraction=(counts[0]+counts[-1])/len(data),review_flag=psi>=PSI_REVIEW_THRESHOLD))
    flagged=any(f["review_flag"] for f in details)
    return dict(base,status="distribution_review_required" if flagged else "no_threshold_crossing",
                review_required=flagged,features=details)
