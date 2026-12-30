from dataclasses import replace
from datetime import datetime,timedelta,timezone
import json
import pytest

from ict_smc_quant.feature_drift import FeatureObservation,freeze_reference,review_reference

T=datetime(2024,1,1,tzinfo=timezone.utc)
def at(i):return T+timedelta(hours=i)
def rows(start,values):
    return [FeatureObservation(at(start+i),tuple(v)) for i,v in enumerate(values)]
def freeze(data):
    return freeze_reference(data,feature_names=("x","y"),scope="XRPUSDT|H1|v1",cutoff=at(100))
def review(ref,data,**kwargs):
    args=dict(feature_names=("x","y"),scope="XRPUSDT|H1|v1",start=at(100),end=at(200))
    args.update(kwargs)
    return review_reference(ref,data,**args)

def test_identical_distribution_zero_psi_and_changed_constant_is_detected():
    values=[(i%10,2.) for i in range(100)]
    ref=freeze(rows(0,values))
    clean=review(ref,rows(100,values))
    assert clean["status"]=="no_threshold_crossing"
    assert all(f["psi"]==0 for f in clean["features"])
    moved=review(ref,rows(100,[(100.,3.)]*100))
    assert moved["status"]=="distribution_review_required"
    assert all(f["outside_reference_fraction"]==1 for f in moved["features"])
    assert all(f["psi"]==pytest.approx(f["kl_reference_to_review"]+f["kl_review_to_reference"]) for f in moved["features"])
    assert clean["reference_sha256"]==moved["reference_sha256"]
    assert moved["training_authorized"] is False and moved["execution_authorized"] is False
    assert not moved["significance_test"]
    json.dumps(moved,allow_nan=False)

def test_future_duplicate_scope_schema_and_invalid_features_rejected():
    data=rows(0,[(1.,2.)]*100)
    ref=freeze(data)
    recent=rows(100,[(1.,2.)]*100)
    with pytest.raises(ValueError):freeze(data+[FeatureObservation(at(100),(1.,2.))])
    with pytest.raises(ValueError):review(ref,recent+[FeatureObservation(at(200),(1.,2.))])
    with pytest.raises(ValueError):review(ref,recent,scope="another venue")
    with pytest.raises(ValueError):review(ref,recent,feature_names=("y","x"))
    with pytest.raises(ValueError):review(ref,recent,start=at(99))
    with pytest.raises(ValueError):review(ref,recent[:1]+recent)
    with pytest.raises(ValueError):review(ref,[replace(recent[0],values=(True,2.))]+recent[1:])
    with pytest.raises(ValueError):review(ref,[replace(recent[0],values=(float("nan"),2.))]+recent[1:])
    with pytest.raises(ValueError):review(replace(ref,observations=101),recent)

def test_short_review_undefined_not_no_drift():
    ref=freeze(rows(0,[(1.,2.)]*100))
    result=review(ref,rows(100,[(2.,3.)]*99))
    assert result["status"]=="insufficient_review_sample"
    assert result["review_required"] is None
    assert result["features"]==[]


def test_binary_proportion_drift_detected_within_reference_support():
    reference=freeze(rows(0,[(float(i%2),2.) for i in range(100)]))
    result=review(reference,rows(100,[(1.,2.)]*100))
    x=result["features"][0]
    assert x["outside_reference_fraction"]==0.
    assert x["review_flag"] and x["psi"]>.25
    assert result["features"][1]["psi"]==0.
