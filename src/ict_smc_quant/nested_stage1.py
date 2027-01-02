"""Nested, purged model-only development validation.

The outer windows are not used to choose hyperparameters. No trading
threshold, sizing, portfolio rule, P&L or sealed lockbox enters selection.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime,timedelta
from hashlib import sha256
from importlib.metadata import version
from math import ceil,exp,isfinite,log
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


def _partition(rows,start,end,gap):
    train=[r for r in rows if r.issued_at<start-gap and r.resolved_at<start-gap]
    val=[r for r in rows if start<=r.issued_at<end and r.resolved_at<end]
    return train,val


def _split(rows,start,end,gap):
    train,val=_partition(rows,start,end,gap)
    if len(train)<100 or len(val)<30 or len({r.label for r in train})<2:
        raise ValueError("insufficient purged two-class training or evaluation rows")
    return train,val


class FitResourceDeferred(RuntimeError):
    """Resource guard declined a fixed, independent model fit."""


def _fit(family,param,train):
    from sklearn.exceptions import ConvergenceWarning
    from threadpoolctl import threadpool_limits
    resources=budget(detect())
    if not resources["training_allowed"]:
        raise FitResourceDeferred("resource guard deferred independent fit")
    if family=="neural_network" and resources["batch_size"]<64:
        raise FitResourceDeferred("resource guard deferred fixed neural batch")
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
    if not total or any(c["score"] is None or c["prior_score"] is None for c in cells):return None
    return {kind:{metric:sum(c[kind][metric]*c["n"] for c in cells)/total for metric in ("log_loss","brier")} for kind in ("score","prior_score")}


def _better(cell):
    return all(cell["score"][m]<cell["prior_score"][m] for m in ("log_loss","brier"))


def choose(trials):
    """Select independently; no outer score or trading return can enter this rule."""
    qualified=[]
    for trial in trials:
        folds=trial["inner_folds"]
        if len(folds)!=3 or not all(f["converged"] for f in folds):continue
        paired=_paired(folds)
        if paired is not None and _better(paired) and sum(_better(f) for f in folds)>=2:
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
    resource_deferred=False
    for (fold,train,outer,inner),drift in zip(planned,drift_reviews):
        family_records=[]
        for family in families:
            trials=[]
            for param in TRIALS[family]:
                cells=[]
                for (a,b),(tr,va) in zip(zip(fold.inner_boundaries,fold.inner_boundaries[1:]),inner):
                    cell=dict(n=len(va),train_n=len(tr),start=a.isoformat(),stop=b.isoformat(),
                        train_sha256=_digest(tr),validation_sha256=_digest(va),last_train_resolution=max(r.resolved_at for r in tr).isoformat(),
                        converged=None,score=None,prior_score=None,status="not_attempted")
                    cells.append(cell)
                    if resource_deferred:continue
                    stage="fit"
                    try:
                        model,converged=_fit(family,param,tr)
                        cell["converged"]=converged
                        if not converged:
                            cell["status"]="nonconverged"
                            continue
                        stage="metrics"
                        score,prior,_,_=_metrics(model,va,tr)
                        cell.update(score=score,prior_score=prior,status="scored")
                    except (FitResourceDeferred,MemoryError):
                        cell["status"]="resource_deferred"
                        resource_deferred=True
                    except Exception:
                        cell["status"]=stage+"_failed"
                trials.append(dict(parameter=param,inner_folds=cells,inner_aggregate=_paired(cells)))
            selected=choose(trials)
            result=dict(family=family,inner_trials=trials,selected_parameter=selected,outer_n=len(outer),
                outer_score=None,outer_prior_score=None,fit_weight_sha256=None,outer_predictions_sha256=None,
                outer_probability_reliability=None,outer_prior_reliability=None,
                outer_status="inner_selection_abstained")
            if resource_deferred:
                result["outer_status"]="resource_not_attempted"
            elif selected is not None:
                stage="fit"
                try:
                    model,converged=_fit(family,selected,train)
                    stage="weights"
                    result["fit_weight_sha256"]=_weights(model)
                    if not converged:
                        result["outer_status"]="outer_fit_not_converged"
                    else:
                        stage="metrics"
                        score,prior,probabilities,p0=_metrics(model,outer,train)
                        train_sha=_digest(train);trained_through=max(t.resolved_at for t in train).isoformat()
                        records=[dict(family=family,parameter=selected,issued_at=r.issued_at.isoformat(),
                            resolved_at=r.resolved_at.isoformat(),sample_sha256=_digest([r]),actual_label=r.label,
                            probability=p,prior_probability=p0,model_weight_sha256=result["fit_weight_sha256"],
                            training_sha256=train_sha,trained_through=trained_through,
                            outer_start=fold.start.isoformat(),outer_end=fold.end.isoformat())
                            for r,p in zip(outer,probabilities)]
                        digest=_sha(records)
                        # Compute the whole evaluation before publishing any score or OOF rows.
                        stage="reliability"
                        labels=[r.label for r in outer]
                        reliability=binary_reliability_report(probabilities,labels)
                        prior_reliability=binary_reliability_report([p0]*len(labels),labels)
                except (FitResourceDeferred,MemoryError):
                    result["outer_status"]="resource_deferred"
                    resource_deferred=True
                except Exception:
                    result["outer_status"]="outer_"+stage+"_failed"
                else:
                    if converged:
                        result.update(outer_status="scored",outer_score=score,outer_prior_score=prior,
                            outer_predictions_sha256=digest,outer_probability_reliability=reliability,
                            outer_prior_reliability=prior_reliability)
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


# Separate fixed-model calibration benchmark; no alteration to nested
# hyperparameter selection and no re-selection on calibration/outer scores.
CALIBRATION_PROTOCOL="fixed-past-only-sigmoid-calibration-v1"
CALIBRATION_MODELS={"logistic_regression":.1,"random_forest_classifier":3}
CALIBRATION_CLIP=1e-6
CALIBRATION_MIN=60
CALIBRATION_MIN_CLASS=10


@dataclass(frozen=True,slots=True)
class CalibrationFold:
    calibration_start:datetime
    outer_start:datetime
    outer_end:datetime


def validate_calibration_plan(folds,lockbox_start,embargo,families):
    folds=tuple(folds);families=tuple(families)
    if (not _utc(lockbox_start) or not isinstance(embargo,timedelta)
            or not timedelta(0)<embargo<=timedelta(days=30)
            or not 2<=len(folds)<=4 or not families or any(type(f) is not str for f in families)
            or len(set(families))!=len(families) or any(f not in CALIBRATION_MODELS for f in families)):
        raise ValueError("invalid fixed calibration plan")
    previous=None
    for f in folds:
        if (type(f) is not CalibrationFold or any(not _utc(v) for v in
                (f.calibration_start,f.outer_start,f.outer_end))
                or not f.calibration_start<f.outer_start-embargo<f.outer_start<f.outer_end<=lockbox_start
                or previous is not None and f.outer_start<previous):
            raise ValueError("invalid or overlapping calibration/outer windows")
        previous=f.outer_end
    return folds,families


def _logit(probability):
    p=min(1-CALIBRATION_CLIP,max(CALIBRATION_CLIP,probability))
    return log(p/(1-p))


def _fit_sigmoid(probabilities,labels):
    """Fixed, regularized monotone sigmoid on distinct calibration labels only."""
    p,y=_binary_inputs(probabilities,labels)
    result=dict(status="insufficient_calibration_observations",observations=len(y),
                positives=sum(y),negatives=len(y)-sum(y),clip=CALIBRATION_CLIP,
                l2_C=1.,solver="lbfgs",slope=None,intercept=None,
                calibration_verified=False,execution_authorized=False)
    if len(y)<CALIBRATION_MIN:return result
    if min(sum(y),len(y)-sum(y))<CALIBRATION_MIN_CLASS:
        return dict(result,status="insufficient_calibration_classes")
    logits=[_logit(v) for v in p]
    if max(logits)-min(logits)<=1e-12:
        return dict(result,status="constant_probability")
    from sklearn.linear_model import LogisticRegression
    from sklearn.exceptions import ConvergenceWarning
    from threadpoolctl import threadpool_limits
    model=LogisticRegression(C=1.,solver="lbfgs",max_iter=300,random_state=17)
    with warnings.catch_warnings(record=True) as caught,threadpool_limits(limits=1):
        warnings.simplefilter("always",ConvergenceWarning)
        model.fit([[v] for v in logits],y)
    if any(issubclass(w.category,ConvergenceWarning) for w in caught):
        return dict(result,status="calibrator_not_converged")
    slope=float(model.coef_[0,0]);intercept=float(model.intercept_[0])
    if not isfinite(slope) or not isfinite(intercept):
        return dict(result,status="nonfinite_calibrator")
    if slope<=0:
        return dict(result,status="nonpositive_slope")
    return dict(result,status="fitted_diagnostic",slope=slope,intercept=intercept)


def _apply_sigmoid(calibrator,probabilities):
    if (calibrator.get("status")!="fitted_diagnostic"
            or calibrator.get("clip")!=CALIBRATION_CLIP
            or not all(type(calibrator.get(k)) in (int,float) and isfinite(calibrator[k])
                       for k in ("slope","intercept")) or calibrator["slope"]<=0):
        raise ValueError("unqualified fixed calibrator")
    p=list(probabilities)
    p,_=_binary_inputs(p,[0]*len(p))
    out=[]
    for v in p:
        z=calibrator["slope"]*_logit(v)+calibrator["intercept"]
        if not isfinite(z):raise ValueError("nonfinite calibrated logit")
        if z>=0:out.append(1/(1+exp(-z)))
        else:
            e=exp(z);out.append(e/(1+e))
    return out


def _calib_scores(probabilities,labels):
    p,y=_binary_inputs(probabilities,labels)
    return _score(p,y),binary_reliability_report(p,y)


def _weighted_calibration_scores(records,names):
    if not records:return None
    count=sum(c["outer_n"] for c in records)
    return {name:{metric:sum(c["outer_n"]*c["outer_scores"][name][metric] for c in records)/count
                  for metric in ("log_loss","brier")} for name in names}


def _calibration_beats_controls(scores):
    return all(scores["calibrated"][metric]<scores[baseline][metric]
               for metric in ("log_loss","brier") for baseline in ("raw","updated_prior"))


def fixed_calibration_development(rows,*,folds,lockbox_start,embargo=timedelta(hours=24),
                                  families=tuple(CALIBRATION_MODELS)):
    """Base fitting, calibration and outer scoring are three separate windows.

    Weak/unavailable calibration remains visible with the raw comparator;
    no search, order authority, promotion, or final holdout access.
    """
    folds,families=validate_calibration_plan(folds,lockbox_start,embargo,families)
    rows=_validate(rows)
    if any(r.issued_at>=lockbox_start or r.resolved_at>=lockbox_start for r in rows):
        raise ValueError("lockbox observations may not enter calibration development")
    evidence=[];predictions=[];by_family={f:[] for f in families}
    resource_deferred=False
    # Precompute splits and exact bounds before any fitting operation.
    split_records=[]
    for fold in folds:
        train,calibration=_partition(rows,fold.calibration_start,fold.outer_start-embargo,embargo)
        _,outer=_partition(rows,fold.outer_start,fold.outer_end,embargo)
        if (any(r.resolved_at>=fold.calibration_start-embargo for r in train)
                or any(r.resolved_at>=fold.outer_start-embargo for r in calibration)
                or any(r.resolved_at>=fold.outer_end for r in outer)):
            raise ValueError("calibration partition chronology mismatch")
        split_records.append((fold,train,calibration,outer))
    for fold,train,calibration,outer in split_records:
        train_digest=_digest(train);calibration_digest=_digest(calibration);outer_digest=_digest(outer)
        trained_through=max((r.resolved_at.isoformat() for r in train),default=None)
        calibration_through=max((r.resolved_at.isoformat() for r in calibration),default=None)
        family_records=[]
        for family in families:
            param=CALIBRATION_MODELS[family]
            result=dict(family=family,parameter=param,status="insufficient_training_or_outer",
                        outer_n=len(outer),base_weights_sha256=None,calibrator=None,
                        outer_predictions_sha256=None,
                        outer_scores={k:None for k in ("raw","base_prior","updated_prior","calibrated")},
                        outer_reliability={k:None for k in ("raw","base_prior","updated_prior","calibrated")},
                        raw_scored=False,calibrated_scored=False)
            family_records.append(result);by_family[family].append(result)
            if resource_deferred:
                result["status"]="resource_not_attempted"
                continue
            if len(train)>=100 and len({r.label for r in train})==2 and len(outer)>=30:
                stage="base_fit"
                try:
                    model,converged=_fit(family,param,train)
                    stage="base_weights"
                    weights=_weights(model)
                    result["base_weights_sha256"]=weights
                    result["status"]="base_not_converged"
                    if converged:
                        base_prior=mean(r.label for r in train)
                        cal_prior=mean(r.label for r in calibration) if calibration else None
                        cal_labels=[r.label for r in calibration]
                        # The base is frozen after training. No outer predictions
                        # or labels have been read by the calibrator at this point.
                        if calibration:
                            stage="calibration_probability"
                            cal_prob,cal_labels=_binary_inputs(_prob(model,calibration),cal_labels)
                            stage="calibration_weights"
                            if _weights(model)!=weights:
                                result["status"]="base_mutated_during_calibration"
                                continue
                            stage="calibrator_fit"
                            calibrator=_fit_sigmoid(cal_prob,cal_labels)
                        else:
                            cal_prob=[]
                            calibrator=dict(status="insufficient_calibration_observations",
                                            observations=0,positives=0,negatives=0,clip=CALIBRATION_CLIP,
                                            l2_C=1.,solver="lbfgs",slope=None,intercept=None,
                                            calibration_verified=False,execution_authorized=False)
                        stage="calibrator_receipt"
                        calibrator.update(base_weight_sha256=weights,calibration_samples_sha256=calibration_digest,
                            calibration_probabilities_sha256=_sha(cal_prob),training_sha256=train_digest,
                            trained_through=trained_through,calibration_through=calibration_through,
                            available_before=fold.outer_start.isoformat(),updated_prior_probability=cal_prior)
                        calibrator["calibrator_sha256"]=_sha(calibrator)
                        result["calibrator"]=calibrator
                        stage="outer_probability"
                        raw,labels=_binary_inputs(_prob(model,outer),[r.label for r in outer])
                        stage="outer_weights"
                        if _weights(model)!=weights:
                            result["status"]="base_mutated_during_outer"
                            continue
                        variants={"raw":raw,"base_prior":[base_prior]*len(raw)}
                        if cal_prior is not None:variants["updated_prior"]=[cal_prior]*len(raw)
                        calibrated=None
                        if calibrator["status"]=="fitted_diagnostic":
                            stage="calibrator_apply"
                            calibrated=_apply_sigmoid(calibrator,raw)
                            variants["calibrated"]=calibrated
                        stage="outer_scores"
                        scores={k:None for k in result["outer_scores"]}
                        reliability={k:None for k in result["outer_reliability"]}
                        for k,p in variants.items():
                            scores[k],reliability[k]=_calib_scores(p,labels)
                        stage="outer_records"
                        records=[dict(family=family,parameter=param,issued_at=r.issued_at.isoformat(),
                            resolved_at=r.resolved_at.isoformat(),sample_sha256=_digest([r]),actual_label=r.label,
                            raw_probability=raw[i],base_prior_probability=base_prior,updated_prior_probability=cal_prior,
                            calibrated_probability=calibrated[i] if calibrated is not None else None,
                            base_weights_sha256=weights,training_sha256=train_digest,
                            calibration_sha256=calibration_digest,
                            calibrator_sha256=calibrator["calibrator_sha256"],trained_through=trained_through,
                            calibration_through=calibration_through,outer_start=fold.outer_start.isoformat(),
                            outer_end=fold.outer_end.isoformat()) for i,r in enumerate(outer)]
                        digest=_sha(records)
                        next_predictions=predictions+records
                        result.update(raw_scored=True,calibrated_scored=calibrated is not None,
                                      outer_scores=scores,outer_reliability=reliability,
                                      outer_predictions_sha256=digest,
                                      status="raw_and_calibrated_scored" if calibrated is not None
                                      else "raw_scored_calibration_abstained")
                        predictions=next_predictions
                except FitResourceDeferred:
                    result["status"]="resource_guard_deferred"
                    resource_deferred=True
                except MemoryError:
                    result["status"]="resource_deferred"
                    resource_deferred=True
                except Exception:
                    result["status"]=stage+"_failed"
        evidence.append(dict(calibration_start=fold.calibration_start.isoformat(),
            outer_start=fold.outer_start.isoformat(),outer_end=fold.outer_end.isoformat(),training_n=len(train),
            calibration_n=len(calibration),outer_n=len(outer),training_sha256=train_digest,
            calibration_sha256=calibration_digest,outer_sha256=outer_digest,
            last_training_resolution=trained_through,last_calibration_resolution=calibration_through,
            families=family_records))
    aggregates={}
    for family,cells in by_family.items():
        raw=[c for c in cells if c["raw_scored"]]
        paired=[c for c in cells if c["calibrated_scored"]]
        matched=_weighted_calibration_scores(paired,("raw","base_prior","updated_prior","calibrated"))
        improvements=sum(_calibration_beats_controls(c["outer_scores"]) for c in paired)
        aggregates[family]=dict(planned_outer_folds=len(folds),planned_outer_samples=sum(c["outer_n"] for c in cells),
            raw_scored_outer_folds=len(raw),raw_scored_samples=sum(c["outer_n"] for c in raw),
            calibrated_outer_folds=len(paired),calibrated_samples=sum(c["outer_n"] for c in paired),
            raw_matched_scores=_weighted_calibration_scores(raw,("raw","base_prior")),
            matched_calibration_scores=matched,folds_beating_both_controls=improvements,
            predictive_calibration_diagnostic_pass=bool(len(paired)==len(folds) and matched is not None
                and _calibration_beats_controls(matched) and improvements>=ceil(2*len(folds)/3)))
    return dict(protocol=CALIBRATION_PROTOCOL,source_fingerprint=fingerprint(),
        development_observation_sha256=_digest(rows),lockbox_start=lockbox_start.isoformat(),
        embargo_seconds=embargo.total_seconds(),fixed_model_parameters={f:CALIBRATION_MODELS[f] for f in families},
        environment_versions={p:version(p) for p in ("numpy","scikit-learn","scipy","threadpoolctl")},
        folds=evidence,aggregates=aggregates,outer_predictions=predictions,
        outer_predictions_sha256=_sha(predictions),calibration_verified=False,
        final_parameters_selected=False,holdout_accessed=False,promotion_allowed=False,execution_authorized=False,
        limitations="Fixed historical proxy diagnostic; distinct past calibration labels; no PnL or trading gate selection.")
