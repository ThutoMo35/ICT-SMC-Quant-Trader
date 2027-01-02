from dataclasses import replace
from datetime import datetime,timedelta,timezone
from hashlib import sha256
import json

import pytest
import numpy as np

from ict_smc_quant import nested_stage1 as n
from ict_smc_quant.stacked_learning import Observation

T=datetime(2024,1,1,tzinfo=timezone.utc)
def at(i):return T+timedelta(hours=i)
def rows():
    # A known monotonic probability signal with occasional wrong labels.
    return [Observation(at(i),at(i)+timedelta(minutes=15),(float(i%2),float(i%5)),
                        (i%2) if i%7 else 1-i%2) for i in range(1000)]
def folds():
    return (n.CalibrationFold(at(300),at(500),at(650)),
            n.CalibrationFold(at(500),at(700),at(850)),
            n.CalibrationFold(at(650),at(850),at(1000)))

def run(data,**kwargs):
    args=dict(folds=folds(),lockbox_start=at(1000),families=("logistic_regression",))
    args.update(kwargs)
    return n.fixed_calibration_development(data,**args)


def fake(monkeypatch):
    calls=[]
    class Model:
        classes_=[0,1]
        def predict_proba(self,x):
            return np.array([[.8,.2] if a[0]==0 else [.2,.8] for a in x])
    def fit(family,param,train):
        calls.append((family,param,tuple(r.issued_at for r in train)))
        return Model(),True
    monkeypatch.setattr(n,"_fit",fit)
    monkeypatch.setattr(n,"_weights",lambda m:"a"*64)
    return calls


def test_fixed_calibration_keeps_base_and_calibrator_frozen_against_outer_label_changes(monkeypatch):
    calls=fake(monkeypatch)
    original=run(rows())
    changed=run([replace(r,label=1-r.label) if at(500)<=r.issued_at<at(650) else r for r in rows()])
    first=original["folds"][0];second=changed["folds"][0]
    assert first["training_sha256"]==second["training_sha256"]
    assert first["calibration_sha256"]==second["calibration_sha256"]
    assert first["families"][0]["calibrator"]==second["families"][0]["calibrator"]
    p=[r for r in original["outer_predictions"] if r["outer_start"]==at(500).isoformat()]
    q=[r for r in changed["outer_predictions"] if r["outer_start"]==at(500).isoformat()]
    assert len(p)==len(q)==150
    assert [(r["raw_probability"],r["calibrated_probability"]) for r in p]==[(r["raw_probability"],r["calibrated_probability"]) for r in q]
    assert first["families"][0]["outer_scores"]!=second["families"][0]["outer_scores"]
    assert first["families"][0]["calibrator"]["status"]=="fitted_diagnostic"
    assert all(t<at(276) for t in calls[0][2])
    assert first["last_training_resolution"]<at(276).isoformat()
    assert first["last_calibration_resolution"]<at(476).isoformat()
    assert all(r["calibrator_sha256"] for r in p)
    assert not original["calibration_verified"] and not original["promotion_allowed"] and not original["execution_authorized"]


def test_label_resolution_embargo_explicit_for_both_sets(monkeypatch):
    fake(monkeypatch);data=rows()
    data[99]=replace(data[99],resolved_at=at(276))
    data[320]=replace(data[320],resolved_at=at(476))
    result=run(data)
    f=result["folds"][0]
    assert f["training_n"]==275
    assert f["calibration_n"]==175
    assert f["last_training_resolution"]<at(276).isoformat()
    assert f["last_calibration_resolution"]<at(476).isoformat()


def test_calibrator_abstains_on_constant_or_reversed_or_insufficient_labels():
    p=[.1,.9]*40
    assert n._fit_sigmoid(p,[0,1]*40)["status"]=="fitted_diagnostic"
    assert n._fit_sigmoid(p,[1,0]*40)["status"]=="nonpositive_slope"
    assert n._fit_sigmoid([.6]*80,[0,1]*40)["status"]=="constant_probability"
    assert n._fit_sigmoid(p,[0]*80)["status"]=="insufficient_calibration_classes"
    assert n._fit_sigmoid(p[:20],[0,1]*10)["status"]=="insufficient_calibration_observations"
    with pytest.raises(ValueError):n._fit_sigmoid([float("nan")]*80,[0,1]*40)


def test_abstentions_not_removed_from_planned_denominator(monkeypatch):
    fake(monkeypatch)
    data=[replace(r,label=1) if at(300)<=r.issued_at<at(476) else r for r in rows()]
    out=run(data);a=out["aggregates"]["logistic_regression"]
    assert a["planned_outer_folds"]==3 and a["calibrated_outer_folds"]<3
    assert not a["predictive_calibration_diagnostic_pass"]
    first=out["folds"][0]["families"][0]
    assert first["status"]=="raw_scored_calibration_abstained"
    assert first["outer_scores"]["raw"] and first["outer_scores"]["calibrated"] is None


def test_lockbox_and_bad_windows_rejected_before_base_fit(monkeypatch):
    monkeypatch.setattr(n,"_fit",lambda *args:pytest.fail("fit called on invalid plan"))
    with pytest.raises(ValueError,match="lockbox"):
        run(rows()+[Observation(at(1000),at(1001),(1.,1.),1)])
    with pytest.raises(ValueError,match="invalid"):
        run(rows(),folds=(n.CalibrationFold(at(499),at(500),at(650)),folds()[1]))
    with pytest.raises(ValueError,match="invalid"):
        run(rows(),families=("neural_network",))


def test_actual_regularized_logistic_and_rf_fit_without_authority():
    r=run(rows(),families=("logistic_regression","random_forest_classifier"))
    for a in r["aggregates"].values():
        assert a["raw_scored_outer_folds"]==3 and a["raw_scored_samples"]==450
        assert a["calibrated_outer_folds"]==3
        assert a["matched_calibration_scores"]["calibrated"] is not None
    assert len(r["outer_predictions"])==900
    assert r["outer_predictions_sha256"]==n._sha(r["outer_predictions"])
    json.dumps(r,allow_nan=False)


def test_exact_plan_rejects_tampering_before_archive(monkeypatch):
    from scripts import fixed_calibration_validation as cli
    from pathlib import Path
    path=Path(__file__).resolve().parents[1]/"docs/research/2026-12-31-fixed-calibration-plan.json"
    raw=path.read_bytes();key=sha256(raw).hexdigest()
    assert cli.parse_plan(raw,key)[0]["symbol"]=="ETHUSDT"
    monkeypatch.setattr(cli,"load",lambda *args:pytest.fail("archive accessed on bad plan"))
    with pytest.raises(ValueError,match="checksum"):cli.run(None,raw,"0"*64)
    bad=json.loads(raw);bad["lockbox_start"]="2021-12-01T00:00:00+00:00"
    b=json.dumps(bad).encode()
    with pytest.raises(ValueError,match="15%"):cli.run(None,b,sha256(b).hexdigest())


def test_mutated_base_prediction_never_scores_or_calibrates(monkeypatch):
    class Mutator:
        classes_=[0,1]
        def __init__(self):self.counter=0
        def predict_proba(self,x):
            self.counter+=1
            return np.array([[.8,.2] if a[0]==0 else [.2,.8] for a in x])
    monkeypatch.setattr(n,"_fit",lambda *args:(Mutator(),True))
    monkeypatch.setattr(n,"_weights",lambda model:str(model.counter).zfill(64))
    out=run(rows())
    assert all(f["families"][0]["status"]=="base_mutated_during_calibration" for f in out["folds"])
    assert out["outer_predictions"]==[] and not out["promotion_allowed"]


def test_resource_guard_deferred_keeps_every_planned_fold(monkeypatch):
    def deferred(*_):raise n.FitResourceDeferred("resource guard deferred independent fit")
    monkeypatch.setattr(n,"_fit",deferred)
    out=run(rows())
    assert [f["families"][0]["status"] for f in out["folds"]]==["resource_guard_deferred","resource_not_attempted","resource_not_attempted"]
    assert out["aggregates"]["logistic_regression"]["planned_outer_folds"]==3
    assert out["aggregates"]["logistic_regression"]["raw_scored_outer_folds"]==0
    assert not out["execution_authorized"]
