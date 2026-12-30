"""Verify nested selection isolation and actual sklearn model-only fitting."""
from dataclasses import replace
from datetime import datetime,timedelta,timezone
from hashlib import sha256
import json

import pytest

from ict_smc_quant import nested_stage1 as n
from ict_smc_quant.stacked_learning import Observation
from scripts import nested_stage1_validation as cli

T=datetime(2024,1,1,tzinfo=timezone.utc)
hour=timedelta(hours=1)
def at(i):return T+i*hour
def rows():
    return [Observation(at(i),at(i)+timedelta(minutes=15),(float(i%2),float(i%5)),i%2) for i in range(600)]
def folds():
    return (n.OuterFold(at(400),at(500),tuple(at(i) for i in (200,250,300,350))),
            n.OuterFold(at(500),at(600),tuple(at(i) for i in (300,350,400,450))))

def run(data,**kw):
    return n.nested_development(data,folds=folds(),lockbox_start=at(600),families=("logistic_regression",),**kw)


def test_outer_selection_and_predictions_invariant_to_current_outer_labels(monkeypatch):
    # Small trusted local fake learner: diagnostics use real sklearn scoring.
    np=pytest.importorskip("numpy");pytest.importorskip("sklearn")
    calls=[]
    class Model:
        classes_=[0,1]
        def predict_proba(self,x):
            return np.array([[.9,.1] if a[0]==0 else [.1,.9] for a in x])
    def fit(family,param,train):
        calls.append(tuple(r.issued_at for r in train))
        return Model(),True
    monkeypatch.setattr(n,"_fit",fit)
    monkeypatch.setattr(n,"_weights",lambda m:"a"*64)
    first=run(rows())
    modified=[replace(r,label=1-r.label) if at(400)<=r.issued_at<at(500) else r for r in rows()]
    second=run(modified)
    a,b=first["folds"][0],second["folds"][0]
    assert a["families"][0]["inner_trials"]==b["families"][0]["inner_trials"]
    assert a["families"][0]["selected_parameter"]==b["families"][0]["selected_parameter"]
    p=[r["probability"] for r in first["oof_predictions"] if r["outer_start"]==at(400).isoformat()]
    q=[r["probability"] for r in second["oof_predictions"] if r["outer_start"]==at(400).isoformat()]
    assert len(p)==100 and p==q
    assert a["families"][0]["outer_score"]!=b["families"][0]["outer_score"]
    ar=a["families"][0]["outer_probability_reliability"]
    br=b["families"][0]["outer_probability_reliability"]
    assert ar["observations"]==100 and br["observations"]==100
    assert ar["classwise_ece"]==pytest.approx(.1)
    assert br["classwise_ece"]==pytest.approx(.9)
    assert ar["mean_normalized_entropy"]==br["mean_normalized_entropy"]
    assert ar["high_confidence_error_rate"]==0. and br["high_confidence_error_rate"]==1.
    assert ar["calibration_verified"] is False and br["execution_authorized"] is False
    assert a["families"][0]["outer_prior_reliability"]["observations"]==100
    assert a["feature_drift_review"]==b["feature_drift_review"]
    assert not a["feature_drift_review"]["training_authorized"]
    assert all(r["trained_through"]<r["outer_start"] for r in first["oof_predictions"])
    assert not first["promotion_allowed"] and first["holdout_accessed"] is False


def test_lockbox_and_overlapping_inner_plans_fail_before_fit(monkeypatch):
    def forbidden(*_):pytest.fail("invalid plan must fail before fitting")
    monkeypatch.setattr(n,"_fit",forbidden)
    with pytest.raises(ValueError,match="lockbox"):
        run(rows()+[Observation(at(600),at(601),(1.,1.),1)])
    bad=n.OuterFold(at(400),at(500),tuple(at(i) for i in (200,250,300,399)))
    with pytest.raises(ValueError,match="inner windows"):
        n.nested_development(rows(),folds=(bad,folds()[1]),lockbox_start=at(600),families=("logistic_regression",))


def test_labels_crossing_inner_embargo_excluded():
    data=rows()
    data[100]=replace(data[100],resolved_at=at(176))
    tr,va=n._split(data,at(200),at(250),timedelta(hours=24))
    assert data[100] not in tr
    assert all(r.resolved_at<at(176) for r in tr)
    assert all(at(200)<=r.issued_at<at(250) and r.resolved_at<at(250) for r in va)


def test_nonconverged_trials_never_qualify(monkeypatch):
    np=pytest.importorskip("numpy");pytest.importorskip("sklearn")
    class Model:
        classes_=[0,1]
        def predict_proba(self,x):return np.array([[.9,.1] if a[0]==0 else [.1,.9] for a in x])
    monkeypatch.setattr(n,"_fit",lambda *args:(Model(),False))
    r=run(rows())
    assert not r["oof_predictions"]
    assert all(f["families"][0]["outer_probability_reliability"] is None for f in r["folds"])
    a=r["aggregates"]["logistic_regression"]
    assert a["scored_outer_folds"]==0 and a["matched_aggregate"] is None and not a["predictive_diagnostic_pass"]


def test_actual_independent_logistic_nested_run_and_lineage():
    pytest.importorskip("sklearn")
    r=run(rows())
    a=r["aggregates"]["logistic_regression"]
    assert a["scored_outer_folds"]==2 and a["scored_samples"]==200 and a["predictive_diagnostic_pass"]
    assert len({p["sample_sha256"] for p in r["oof_predictions"]})==200
    assert all(len(p["model_weight_sha256"])==64 for p in r["oof_predictions"])
    assert r["oof_predictions_sha256"]==n._sha(r["oof_predictions"])
    assert r["final_parameters_selected"] is False
    for f in r["folds"]:
        field=f["families"][0]
        diag=field["outer_probability_reliability"]
        assert diag["observations"]==field["outer_n"]
        assert diag["brier_score"]==pytest.approx(field["outer_score"]["brier"])
        assert sum(b["count"] for b in diag["bins"])==field["outer_n"]
        assert diag["calibration_verified"] is False
        assert field["outer_prior_reliability"]["brier_score"]==pytest.approx(field["outer_prior_score"]["brier"])
    json.dumps(r,allow_nan=False)


def test_plan_checksum_and_lockbox_rejected_before_archive(monkeypatch):
    monkeypatch.setattr(cli,"load",lambda *_:pytest.fail("must not read archive"))
    p={"protocol":n.PROTOCOL,"symbol":"BTCUSDT","data_start":"2024-01-01T00:00:00+00:00",
       "lockbox_start":"2024-12-01T00:00:00+00:00","study_end":"2025-01-01T00:00:00+00:00",
       "embargo_seconds":86400,"families":["logistic_regression"],"outer_folds":[]}
    raw=json.dumps(p).encode()
    with pytest.raises(ValueError,match="checksum"):
        cli.run(None,raw,"0"*64)
    with pytest.raises(ValueError,match="15%"):
        cli.run(None,raw,sha256(raw).hexdigest())


@pytest.mark.parametrize("family,param",[("random_forest_classifier",3),("neural_network",8)])
def test_actual_family_parameters_and_predictions(family,param):
    pytest.importorskip("sklearn")
    model,converged=n._fit(family,param,rows()[:200])
    assert type(converged) is bool
    assert len(n._prob(model,rows()[210:240]))==30
    params=model.get_params()
    if family=="random_forest_classifier":
        assert params["max_depth"]==3 and params["n_jobs"]==1
    else:
        assert params["mlpclassifier__hidden_layer_sizes"]==(8,) and params["mlpclassifier__shuffle"] is False


def test_outer_feature_shift_does_not_select_new_hyperparameters(monkeypatch):
    np=pytest.importorskip("numpy");pytest.importorskip("sklearn")
    class Model:
        classes_=[0,1]
        def predict_proba(self,x):return np.array([[.9,.1] if a[0]==0 else [.1,.9] for a in x])
    monkeypatch.setattr(n,"_fit",lambda *args:(Model(),True))
    monkeypatch.setattr(n,"_weights",lambda m:"a"*64)
    base=run(rows())["folds"][0]
    shifted=[replace(r,features=(r.features[0],100.)) if at(400)<=r.issued_at<at(500) else r for r in rows()]
    new=run(shifted)["folds"][0]
    assert base["families"][0]["inner_trials"]==new["families"][0]["inner_trials"]
    assert base["families"][0]["selected_parameter"]==new["families"][0]["selected_parameter"]
    assert base["feature_drift_review"]["reference_sha256"]==new["feature_drift_review"]["reference_sha256"]
    assert new["feature_drift_review"]["status"]=="distribution_review_required"
    assert new["feature_drift_review"]["features"][1]["outside_reference_fraction"]==1.
    assert new["feature_drift_review"]["execution_authorized"] is False
