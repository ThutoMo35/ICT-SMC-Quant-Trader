"""Purged out-of-fold independent learners and dependent stack (shadow research)."""
from dataclasses import dataclass
from datetime import datetime,timedelta
from hashlib import sha256
from math import isfinite
from statistics import mean
from typing import Sequence
import json,pickle
from .hardware_profile import detect,budget
from .ml_catalogue import build
from .neural_ecosystem import NeuralModelRegistry,ModelCard,ModelStage
from .sequence_intelligence import binary_entropy_summary, ensemble_entropy

BASES=("logistic_regression","random_forest_classifier","extra_trees_classifier","gradient_boosting_classifier")
GAP=timedelta(hours=24)
THRESHOLD=.55

@dataclass(frozen=True,slots=True)
class Observation:
    issued_at:datetime
    resolved_at:datetime
    features:tuple[float,...]
    label:int

def _validate(rows):
    rows=tuple(rows)
    if not 1<=len(rows)<=50000:raise ValueError("bounded observations required")
    dim=len(rows[0].features);last=None
    if not 1<=dim<=64:raise ValueError("feature dimensions")
    for r in rows:
        if (type(r) is not Observation or r.issued_at.utcoffset()!=timedelta(0) or r.resolved_at.utcoffset()!=timedelta(0)
            or not r.issued_at<r.resolved_at or last is not None and r.issued_at<=last
            or len(r.features)!=dim or any(not isfinite(v) for v in r.features)
            or type(r.label) is not int or r.label not in (0,1)):
            raise ValueError("invalid or nonchronological observation")
        last=r.issued_at
    return rows

def _digest(rows):
    payload=[[r.issued_at.isoformat(),r.resolved_at.isoformat(),list(r.features),r.label] for r in rows]
    return sha256(json.dumps(payload,separators=(",",":"),allow_nan=False).encode()).hexdigest()

def _weights(model):
    # Integrity fingerprint of the in-memory fitted estimator, not a pickle
    # loading or artifact distribution interface.
    return sha256(pickle.dumps(model,protocol=5)).hexdigest()

def fold_rows(rows,start,end):
    if not start<end or start.utcoffset()!=timedelta(0) or end.utcoffset()!=timedelta(0):raise ValueError("invalid fold")
    train=[r for r in rows if r.issued_at<start-GAP and r.resolved_at<start-GAP]
    val=[r for r in rows if start<=r.issued_at<end and r.resolved_at<end]
    if len(train)<100 or len(val)<30 or len({r.label for r in train})<2:raise ValueError("insufficient purged fold")
    return train,val

def _score(prob,labels):
    from sklearn.metrics import brier_score_loss,log_loss
    return dict(brier=float(brier_score_loss(labels,prob)),log_loss=float(log_loss(labels,prob,labels=[0,1])))

def _pool_entropy(matrix):
    diagnostics=[ensemble_entropy(tuple((1-float(p),float(p)) for p in row)) for row in matrix]
    return dict(mean_mixture_normalized_entropy=mean(r["mixture_normalized_entropy"] for r in diagnostics),
                mean_member_normalized_entropy=mean(r["mean_member_normalized_entropy"] for r in diagnostics),
                mean_normalized_js_disagreement=mean(r["normalized_js_disagreement"] for r in diagnostics),
                n=len(diagnostics),calibration_verified=False,execution_authorized=False)

def _fit_base(name,train):
    from threadpoolctl import threadpool_limits
    r=budget(detect())
    if not r["training_allowed"]:raise RuntimeError("resource guard deferred model fit")
    r=dict(r,workers=1)
    model=build(name,r,seed=17)
    if name=="logistic_regression":model.set_params(logisticregression__C=.1)
    with threadpool_limits(limits=1):model.fit([v.features for v in train],[v.label for v in train])
    return model

def _prob(model,rows):
    from threadpoolctl import threadpool_limits
    with threadpool_limits(limits=1):return model.predict_proba([v.features for v in rows])[:,list(model.classes_).index(1)]

@dataclass
class FrozenStack:
    base_models:dict
    meta:object
    cutoff:datetime
    prior:float
    registry:NeuralModelRegistry
    receipt:dict

def fit_stack(rows,boundaries):
    """No joint hyperparameter tuning: only chronologically OOF columns enter meta."""
    import numpy as np
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    from threadpoolctl import threadpool_limits
    rows=_validate(rows); boundaries=tuple(boundaries)
    if len(boundaries)!=4 or any(a>=b for a,b in zip(boundaries,boundaries[1:])):raise ValueError("three ordered OOF folds required")
    end=boundaries[-1]
    if any(r.issued_at>=end or r.resolved_at>=end for r in rows):raise ValueError("development data crossed cutoff")
    folds=[];oof=[];labels=[];prior_oof=[];oof_ids=[]
    for start,stop in zip(boundaries,boundaries[1:]):
        train,val=fold_rows(rows,start,stop)
        ps=[_prob(_fit_base(name,train),val) for name in BASES]
        a=np.column_stack(ps)
        ys=[r.label for r in val]
        oof.extend(a.tolist()); labels.extend(ys);oof_ids.extend(r.issued_at.isoformat() for r in val)
        prior=mean(r.label for r in train);prior_oof.extend([prior]*len(val))
        folds.append(dict(start=start.isoformat(),end=stop.isoformat(),train_n=len(train),oof_n=len(val),
            train_digest=_digest(train),validation_digest=_digest(val),
            last_train_resolution=max(r.resolved_at for r in train).isoformat()))
    if len(set(oof_ids))!=len(oof_ids) or len(set(labels))<2:raise ValueError("duplicate or single-class OOF evidence")
    matrix=np.asarray(oof)
    if not np.isfinite(matrix).all() or (matrix<0).any() or (matrix>1).any():raise ValueError("nonfinite OOF prediction")
    r=budget(detect())
    if not r["training_allowed"]:raise RuntimeError("resource guard deferred meta fit")
    meta=make_pipeline(StandardScaler(),LogisticRegression(C=.1,max_iter=300,random_state=17))
    with threadpool_limits(limits=1):meta.fit(matrix,labels)
    final_train=[r for r in rows if r.issued_at<end-GAP and r.resolved_at<end-GAP]
    if len(final_train)<100 or len({r.label for r in final_train})<2:raise ValueError("insufficient final training")
    models={name:_fit_base(name,final_train) for name in BASES}
    reg=NeuralModelRegistry();td=_digest(final_train)
    for name,m in models.items():
        reg.register(ModelCard(name,name,"1",ModelStage.TRAINED,"protected-ffd-v1",td,_weights(m)))
    od=sha256(json.dumps([oof_ids,oof,labels],separators=(",",":"),allow_nan=False).encode()).hexdigest()
    reg.register(ModelCard("stack","stacked_ensemble","1",ModelStage.TRAINED,"four-oof-probabilities-v1",od,_weights(meta)))
    for name in BASES:reg.link(name,"stack","ensemble_member")
    # Correlation diagnostic, not proof of statistically independent evidence.
    correlation={}
    for i,a in enumerate(BASES):
        for j,b in enumerate(BASES[:i]):
            x,y=matrix[:,i],matrix[:,j]
            correlation[a+"|"+b]=float(np.corrcoef(x,y)[0,1]) if np.std(x)>1e-12 and np.std(y)>1e-12 else None
    prior=mean(r.label for r in final_train)
    receipt=dict(folds=folds,oof_examples=len(oof),final_training_examples=len(final_train),prior=prior,
                 oof_base_scores={name:_score(matrix[:,i],labels) for i,name in enumerate(BASES)},
                 oof_equal_score=_score(matrix.mean(axis=1),labels),oof_prior_score=_score(prior_oof,labels),
                 oof_entropy_by_model={name:binary_entropy_summary(matrix[:,i]) for i,name in enumerate(BASES)},
                 oof_probability_disagreement=_pool_entropy(matrix),
                 oof_correlation=correlation,oof_digest=od,dependency_plan=reg.dependency_plan("stack"),
                 model_cards=[dict(id=c.model_id,architecture=c.architecture_key,training_digest=c.training_dataset_digest,
                                   weights_digest=c.weights_digest,stage=c.stage.value) for c in reg.list_models()],
                 cutoff=end.isoformat(),model_parameters="fixed independent learners; fixed meta C=.1; no tuning",
                 promotion_allowed=False,execution_authorized=False)
    return FrozenStack(models,meta,end,prior,reg,receipt)

def evaluate_stack(stack,rows):
    """Locked historical evaluation. Returns predictions only for diagnostic replay."""
    import numpy as np
    from threadpoolctl import threadpool_limits
    rows=_validate(rows)
    if len(rows)<30 or any(r.issued_at<stack.cutoff for r in rows):raise ValueError("evaluation overlaps training")
    if set(stack.base_models)!=set(BASES):raise ValueError("missing dependency")
    for name,model in (*stack.base_models.items(),("stack",stack.meta)):
        if _weights(model)!=stack.registry.get(name).weights_digest:raise ValueError("frozen model digest mismatch")
    p=np.column_stack([_prob(stack.base_models[name],rows) for name in BASES])
    with threadpool_limits(limits=1):stacked=stack.meta.predict_proba(p)[:,list(stack.meta.classes_).index(1)]
    predictions={name:p[:,i] for i,name in enumerate(BASES)}
    predictions.update(equal=p.mean(axis=1),stack=stacked,prior=np.full(len(rows),stack.prior))
    labels=[r.label for r in rows]
    scores={name:_score(prob,labels) for name,prob in predictions.items()}
    passed=all(scores["stack"][m]<scores[control][m] for control in ("prior","equal") for m in ("brier","log_loss"))
    return dict(scores=scores,entropy_by_model={name:binary_entropy_summary(prob) for name,prob in predictions.items()},
                probability_disagreement=_pool_entropy(p),predictive_gate=bool(passed),evaluation_examples=len(rows),promotion_allowed=False,execution_authorized=False),predictions
