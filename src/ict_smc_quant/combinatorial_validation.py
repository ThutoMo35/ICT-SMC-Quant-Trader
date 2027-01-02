"""Fixed-model combinatorial purged development paths, not causal forward testing."""
from datetime import datetime,timedelta
from hashlib import sha256
from itertools import combinations
from pathlib import Path
from importlib.metadata import version
from statistics import median

from .nested_stage1 import FitResourceDeferred,_fit,_metrics,_sha,fingerprint as nested_fingerprint
from .stacked_learning import _validate,_digest,_weights,_score

PROTOCOL="fixed-model-cpcv-6-2-v1"
GROUPS=6
TEST_GROUPS=2
PATHS=5
FIXED_PARAMETERS={"logistic_regression":.1,"random_forest_classifier":3,"neural_network":8}


def _utc(t):
    return isinstance(t,datetime) and t.utcoffset()==timedelta(0)


def fingerprint():
    return _sha([sha256(Path(__file__).read_bytes()).hexdigest(),nested_fingerprint()])


def split_plan(rows,boundaries,*,lockbox_start,embargo):
    """Freeze six calendar groups, preserve label overlap and embargo checks."""
    boundaries=tuple(boundaries)
    if (len(boundaries)!=GROUPS+1 or any(not _utc(t) for t in boundaries)
            or any(a>=b for a,b in zip(boundaries,boundaries[1:]))
            or not _utc(lockbox_start) or boundaries[-1]!=lockbox_start
            or not isinstance(embargo,timedelta) or not timedelta(0)<embargo<=timedelta(days=30)):
        raise ValueError("invalid CPCV calendar plan")
    rows=_validate(rows)
    if any(r.issued_at<boundaries[0] or r.issued_at>=lockbox_start or r.resolved_at>=lockbox_start for r in rows):
        raise ValueError("observation outside development or crosses lockbox")
    grouped=[[r for r in rows if a<=r.issued_at<b] for a,b in zip(boundaries,boundaries[1:])]
    if any(len(g)<30 for g in grouped):
        raise ValueError("each CPCV group requires at least 30 observations")
    splits=[]
    for indexes in combinations(range(GROUPS),TEST_GROUPS):
        # Extend each test group's exclusion through late test-label resolution
        # and a fixed post-test embargo. Closed resolution intervals at the
        # start are purged conservatively; exact embargo end is eligible.
        excluded=[(boundaries[g],max(boundaries[g+1],max(r.resolved_at for r in grouped[g]))+embargo)
                  for g in indexes]
        pool=[r for g,group in enumerate(grouped) if g not in indexes for r in group]
        train=[r for r in pool if all(r.resolved_at<a or r.issued_at>=b for a,b in excluded)]
        test=[r for g in indexes for r in grouped[g]]
        if len(train)<100 or len({r.label for r in train})<2:
            raise ValueError("insufficient purged two-class CPCV training")
        splits.append(dict(test_groups=indexes,train=train,test=test,excluded=excluded,
                           purged_count=len(pool)-len(train)))
    return grouped,splits


def validate_cpcv(rows,*,boundaries,lockbox_start,embargo=timedelta(hours=24),family="random_forest_classifier"):
    """1 fixed model, all 15 splits; 5 deterministic complete alternate paths.

    Train can include groups chronologically later than a test group. Purging
    prevents overlap of labeled intervals; it does not make this a live test.
    No model selection, threshold tuning, PnL or PBO calculation takes place.
    """
    if family not in FIXED_PARAMETERS:
        raise ValueError("unsupported fixed model family")
    boundaries=tuple(boundaries)
    grouped,splits=split_plan(rows,boundaries,lockbox_start=lockbox_start,embargo=embargo)
    param=FIXED_PARAMETERS[family]
    paths=[[] for _ in range(PATHS)]
    next_path=[0]*GROUPS
    split_receipts=[]
    resource_deferred=False
    for split_id,split in enumerate(splits):
        train,test,indexes=split["train"],split["test"],split["test_groups"]
        assignments={g:next_path[g] for g in indexes}
        for g in indexes:next_path[g]+=1
        receipt=dict(split_id=split_id,test_groups=list(indexes),group_path_assignment=assignments,
            training_n=len(train),test_n=len(test),purged_count=split["purged_count"],
            exclusion_windows=[[a.isoformat(),b.isoformat()] for a,b in split["excluded"]],
            training_sha256=_digest(train),test_sha256=_digest(test),
            model_weight_sha256=None,latest_training_resolution=max(r.resolved_at for r in train).isoformat(),
            future_training_relative_to_test=any(r.issued_at>=test[0].issued_at for r in train),
            converged=None,score=None,prior_score=None,status="not_attempted")
        split_receipts.append(receipt)
        if resource_deferred:
            continue
        stage="fit"
        try:
            model,converged=_fit(family,param,train)
            receipt["converged"]=converged
            stage="weights"
            receipt["model_weight_sha256"]=_weights(model)
            if not converged:
                receipt["status"]="nonconverged"
                continue
            stage="metrics"
            score,prior,probs,p0=_metrics(model,test,train)
        except (FitResourceDeferred,MemoryError):
            # Retain all assignments, but do not repeatedly request unavailable compute.
            receipt["status"]="resource_deferred"
            resource_deferred=True
            continue
        except Exception:
            # A bounded split failed; retain its lineage, never exception text or scores.
            receipt["status"]=stage+"_failed"
            continue
        if converged:
            receipt.update(score=score,prior_score=prior,status="scored")
            offset=0
            for g in indexes:
                path=assignments[g]
                for r,p in zip(grouped[g],probs[offset:offset+len(grouped[g])]):
                    paths[path].append(dict(group_id=g,split_id=split_id,path_id=path,
                        sample_sha256=_digest([r]),issued_at=r.issued_at.isoformat(),
                        resolved_at=r.resolved_at.isoformat(),label=r.label,probability=p,prior_probability=p0,
                        model_weight_sha256=receipt["model_weight_sha256"],training_sha256=receipt["training_sha256"]))
                offset+=len(grouped[g])
    if next_path!=[PATHS]*GROUPS:
        raise RuntimeError("invalid combinatorial path coverage")
    all_n=sum(len(g) for g in grouped)
    expected={_digest([r]) for group in grouped for r in group}
    result=[]
    for path_id,records in enumerate(paths):
        records.sort(key=lambda r:r["issued_at"])
        complete=(len(records)==all_n and {r["sample_sha256"] for r in records}==expected)
        scores=prior=None
        if complete:
            labels=[r["label"] for r in records]
            scores=_score([r["probability"] for r in records],labels)
            prior=_score([r["prior_probability"] for r in records],labels)
        result.append(dict(path_id=path_id,expected_n=all_n,scored_n=len(records),
            complete=complete,score=scores,prior_score=prior,predictions_sha256=_sha(records),predictions=records))
    complete=[p for p in result if p["complete"]]
    distribution=None
    if len(complete)==PATHS:
        distribution={m:dict(minimum=min(p["score"][m] for p in complete),
            median=median(p["score"][m] for p in complete),maximum=max(p["score"][m] for p in complete),
            median_difference_from_matched_prior=median(p["score"][m]-p["prior_score"][m] for p in complete))
            for m in ("log_loss","brier")}
    return dict(protocol=PROTOCOL,source_fingerprint=fingerprint(),family=family,parameter=param,
        environment_versions={p:version(p) for p in ("numpy","scikit-learn","scipy","threadpoolctl")},
        boundaries=[b.isoformat() for b in boundaries],lockbox_start=lockbox_start.isoformat(),
        embargo_seconds=embargo.total_seconds(),group_sizes=[len(g) for g in grouped],
        development_sha256=_digest([r for g in grouped for r in g]),split_count=len(splits),
        path_count=PATHS,complete_paths=len(complete),path_score_distribution=distribution,
        splits=split_receipts,paths=result,
        assignment="lexicographic split order; each group occurrence assigned to the next path; never selected by score",
        pbo=None,pbo_status="not_applicable_to_fixed_classifier_paths",
        forward_test=False,paths_statistically_independent=False,holdout_accessed=False,
        promotion_allowed=False,execution_authorized=False)
