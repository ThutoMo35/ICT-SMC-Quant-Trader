"""Nested, purged model-only development validation.

The outer windows are not used to choose hyperparameters. No trading
threshold, sizing, portfolio rule, P&L or sealed lockbox enters selection.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime,timedelta
from hashlib import sha256
from importlib.metadata import version
from math import ceil
from pathlib import Path
from statistics import mean
import json
import warnings

from .hardware_profile import detect,budget
from .ml_catalogue import build
from .stacked_learning import Observation,_validate,_digest,_score,_prob,_weights
from .feature_drift import FeatureObservation,freeze_reference,review_reference
from .validation import binary_reliability_report, _binary_inputs

PROTOCOL="nested-model-stage1-v1"
TRIALS={
    "logistic_regression":(.1,1.0),
    "random_forest_classifier":(3,5),
    "neural_network":(8,16),
}


@dataclass(frozen=True,slots=True)
class OuterFold:
    start:datetime
    end:datetime
    inner_boundaries:tuple[datetime,...]


def _utc(t):
    return isinstance(t,datetime) and t.utcoffset()==timedelta(0)


def _sha(value):
    return sha256(json.dumps(value,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()


def fingerprint():
    root=Path(__file__).resolve().parent
    paths=("nested_stage1.py","stacked_learning.py","ml_catalogue.py","hardware_profile.py","feature_drift.py","validation.py","sequence_intelligence.py")
    return _sha([(p,sha256((root/p).read_bytes()).hexdigest()) for p in paths])


def validate_plan(folds,lockbox_start,embargo,families):
    folds=tuple(folds);families=tuple(families)
    if (not _utc(lockbox_start) or not isinstance(embargo,timedelta) or not timedelta(0)<embargo<=timedelta(days=30)
        or not 2<=len(folds)<=4 or not families or len(set(families))!=len(families)
        or any(f not in TRIALS for f in families)):
        raise ValueError("invalid nested model validation plan")
    previous=None
    for fold in folds:
        if (type(fold) is not OuterFold or not _utc(fold.start) or not _utc(fold.end) or not fold.start<fold.end<=lockbox_start
            or previous is not None and fold.start<previous):
            raise ValueError("overlapping or invalid outer windows")
        inner=fold.inner_boundaries
        if (type(inner) is not tuple or len(inner)!=4 or any(not _utc(t) for t in inner)
            or any(a>=b for a,b in zip(inner,inner[1:])) or inner[-1]>fold.start-embargo):
            raise ValueError("inner windows reach outer training embargo")
        previous=fold.end
    return folds,families


def _split(rows,start,end,gap):
    train=[r for r in rows if r.issued_at<start-gap and r.resolved_at<start-gap]
    val=[r for r in rows if start<=r.issued_at<end and r.resolved_at<end]
    if len(train)<100 or len(val)<30 or len({r.label for r in train})<2:
        raise ValueError("insufficient purged two-class training or evaluation rows")
    return train,val


def _fit(family,param,train):
    from sklearn.exceptions import ConvergenceWarning
    from threadpoolctl import threadpool_limits
    resources=budget(detect())
    if not resources["training_allowed"]:
        raise RuntimeError("resource guard deferred independent fit")
    if family=="neural_network" and resources["batch_size"]<64:
        raise RuntimeError("resource guard deferred fixed neural batch")
    model=build(family,dict(resources,workers=1),seed=17)
    if family=="logistic_regression":
        model.set_params(logisticregression__C=param)
    elif family=="random_forest_classifier":
        model.set_params(max_depth=param)
    elif family=="neural_network":
        model.set_params(mlpclassifier__hidden_layer_sizes=(param,),mlpclassifier__max_iter=40,
                         mlpclassifier__alpha=.01,mlpclassifier__batch_size=64,mlpclassifier__shuffle=False)
    else:
        raise ValueError("unknown predeclared model")
    with warnings.catch_warnings(record=True) as captured,threadpool_limits(limits=1):
        warnings.simplefilter("always",ConvergenceWarning)
        model.fit([r.features for r in train],[r.label for r in train])
    return model,not any(issubclass(w.category,ConvergenceWarning) for w in captured)


def _metrics(model,validation,training):
    probabilities,labels=_binary_inputs(_prob(model,validation),[r.label for r in validation])
    prior=mean(r.label for r in training)
    return _score(probabilities,labels),_score([prior]*len(labels),labels),probabilities,prior


def _paired(cells):
    total=sum(c["n"] for c in cells)
    if not total:return None
    return {kind:{metric:sum(c[kind][metric]*c["n"] for c in cells)/total for metric in ("log_loss","brier")} for kind in ("score","prior_score")}


def _better(cell):
    return all(cell["score"][m]<cell["prior_score"][m] for m in ("log_loss","brier"))


def choose(trials):
    """Select independently; no outer score or trading return can enter this rule."""
    qualified=[]
    for trial in trials:
        folds=trial["inner_folds"]
        paired=_paired(folds)
        if all(f["converged"] for f in folds) and _better(paired) and sum(_better(f) for f in folds)>=2:
            qualified.append((paired["score"]["log_loss"],trial["parameter"]))
    return min(qualified)[1] if qualified else None


def nested_development(rows,*,folds,lockbox_start,embargo=timedelta(hours=24),families=tuple(TRIALS),
                       feature_names=None,feature_scope="nested_development_inputs"):
    """Each outer prediction comes from a model selected on earlier inner folds.

    The input must contain development observations only. No final holdout
    rows are accepted, no model is promoted, and outer metrics are not a
    substitute for independent live/lockbox validation.
    """
    folds,families=validate_plan(folds,lockbox_start,embargo,families)
    rows=_validate(rows)
    if any(r.issued_at>=lockbox_start or r.resolved_at>=lockbox_start for r in rows):
        raise ValueError("lockbox observations may not enter development")
    # Establish every split's evidence before expensive model fits.
    planned=[]
    for fold in folds:
        train,outer=_split(rows,fold.start,fold.end,embargo)
        inner=[_split(train,a,b,embargo) for a,b in zip(fold.inner_boundaries,fold.inner_boundaries[1:])]
        planned.append((fold,train,outer,inner))
    names = tuple(f"feature_{i}" for i in range(len(rows[0].features))) if feature_names is None else tuple(feature_names)
    # Histograms use strictly purged training inputs. No labels, OOF scores,
    # P&L or outer distribution can adjust the predeclared model search.
    drift_reviews=[]
    for fold,train,outer,_ in planned:
        reference=freeze_reference((FeatureObservation(r.issued_at,tuple(r.features)) for r in train),
            feature_names=names,scope=feature_scope,cutoff=fold.start-embargo)
        drift=review_reference(reference,(FeatureObservation(r.issued_at,tuple(r.features)) for r in outer),
            feature_names=names,scope=feature_scope,start=fold.start,end=fold.end)
        drift_reviews.append(dict(drift,sample_basis="matured historical model observations; not live feature stream"))
    evidence=[];oof=[];by_family={f:[] for f in families}
    for (fold,train,outer,inner),drift in zip(planned,drift_reviews):
        family_records=[]
        for family in families:
            trials=[]
            for param in TRIALS[family]:
                cells=[]
                for (a,b),(tr,va) in zip(zip(fold.inner_boundaries,fold.inner_boundaries[1:]),inner):
                    model,converged=_fit(family,param,tr)
                    score,prior,_,_=_metrics(model,va,tr)
                    cells.append(dict(n=len(va),train_n=len(tr),start=a.isoformat(),stop=b.isoformat(),
                        train_sha256=_digest(tr),validation_sha256=_digest(va),last_train_resolution=max(r.resolved_at for r in tr).isoformat(),
                        converged=converged,score=score,prior_score=prior))
                trials.append(dict(parameter=param,inner_folds=cells,inner_aggregate=_paired(cells)))
            selected=choose(trials)
            result=dict(family=family,inner_trials=trials,selected_parameter=selected,outer_n=len(outer),
                outer_score=None,outer_prior_score=None,fit_weight_sha256=None,outer_predictions_sha256=None,
                outer_probability_reliability=None,outer_prior_reliability=None,
                outer_status="inner_selection_abstained")
            if selected is not None:
                model,converged=_fit(family,selected,train)
                result["fit_weight_sha256"]=_weights(model)
                if not converged:
                    result["outer_status"]="outer_fit_not_converged"
                else:
                    score,prior,probabilities,p0=_metrics(model,outer,train)
                    train_sha=_digest(train);trained_through=max(t.resolved_at for t in train).isoformat()
                    records=[dict(family=family,parameter=selected,issued_at=r.issued_at.isoformat(),
                        resolved_at=r.resolved_at.isoformat(),sample_sha256=_digest([r]),actual_label=r.label,
                        probability=p,prior_probability=p0,model_weight_sha256=result["fit_weight_sha256"],
                        training_sha256=train_sha,trained_through=trained_through,
                        outer_start=fold.start.isoformat(),outer_end=fold.end.isoformat())
                        for r,p in zip(outer,probabilities)]
                    result.update(outer_status="scored",outer_score=score,outer_prior_score=prior,outer_predictions_sha256=_sha(records))
                    # Evaluation-only: the inner chooser never sees this receipt.
                    labels=[r.label for r in outer]
                    result["outer_probability_reliability"]=binary_reliability_report(probabilities,labels)
                    result["outer_prior_reliability"]=binary_reliability_report([p0]*len(labels),labels)
                    by_family[family].append(dict(n=len(outer),score=score,prior_score=prior))
                    oof.extend(records)
            family_records.append(result)
        evidence.append(dict(start=fold.start.isoformat(),end=fold.end.isoformat(),inner_boundaries=[t.isoformat() for t in fold.inner_boundaries],
            training_n=len(train),outer_n=len(outer),training_sha256=_digest(train),outer_sha256=_digest(outer),
            last_training_resolution=max(r.resolved_at for r in train).isoformat(),feature_drift_review=drift,families=family_records))
    aggregates={}
    for family,cells in by_family.items():
        paired=_paired(cells);n=sum(c["n"] for c in cells)
        all_folds=len(cells)==len(folds)
        aggregates[family]=dict(scored_outer_folds=len(cells),planned_outer_folds=len(folds),scored_samples=n,
            planned_samples=sum(len(p[2]) for p in planned),matched_aggregate=paired,
            predictive_diagnostic_pass=bool(all_folds and _better(paired) and sum(_better(c) for c in cells)>=ceil(2*len(folds)/3)))
    return dict(protocol=PROTOCOL,source_fingerprint=fingerprint(),development_observation_sha256=_digest(rows),
        lockbox_start=lockbox_start.isoformat(),embargo_seconds=embargo.total_seconds(),families=list(families),
        trial_counts={f:len(TRIALS[f]) for f in families},environment_versions={p:version(p) for p in ("numpy","scikit-learn","scipy","threadpoolctl")},
        folds=evidence,aggregates=aggregates,oof_predictions=oof,oof_predictions_sha256=_sha(oof),
        holdout_accessed=False,final_parameters_selected=False,promotion_allowed=False,execution_authorized=False,
        limitations="Nested development diagnostic only. No independent lockbox or broker execution evidence; no PnL optimization.")
