from datetime import timedelta
import pytest
from scripts.independent_model_tuning import split,select,BOUNDARIES,GAP,evaluate,TRIALS

def test_resolved_labels_cannot_cross_fold_gap():
    start,stop=BOUNDARIES[:2]
    rows=[]
    for i in range(110):
        t=start-timedelta(days=10,hours=i)
        rows.append(({"signal_available_at":t,"at":t+timedelta(hours=1)},[0.],i%2))
    # Earlier signal whose outcome does not mature before pre-test gap.
    rows.append(({"signal_available_at":start-timedelta(days=2),"at":start-GAP},[0.],1))
    for i in range(60):
        t=start+timedelta(hours=i)
        rows.append(({"signal_available_at":t,"at":t+timedelta(minutes=30)},[0.],i%2))
    rows.append(({"signal_available_at":stop-timedelta(minutes=1),"at":stop},[0.],1))
    a,b=split(rows,start,stop)
    assert len(a)==110 and len(b)==60
    assert all(r["at"]<start-GAP for r,_,_ in a)
    assert all(r["at"]<stop for r,_,_ in b)

def cell(spec,loss,prior=.7,better_folds=3):
    return dict(spec=list(spec),mean_log_loss=loss,mean_prior_log_loss=prior,
                mean_brier=.2,mean_prior_brier=.25,folds=[
                dict(log_loss=loss if i<better_folds else .9,prior_log_loss=.7,
                     brier=.2,prior_brier=.25) for i in range(3)])
def test_selection_is_per_family_and_requires_base_rate_improvement():
    rows=[cell(TRIALS[0],.62),cell(TRIALS[1],.64),
          cell(TRIALS[2],.72),cell(TRIALS[3],.71),
          cell(TRIALS[4],.61,better_folds=1),cell(TRIALS[5],.65)]
    assert select(rows)==[list(TRIALS[0])]

def test_changed_development_receipt_rejected_before_data_access():
    with pytest.raises(ValueError,match="checksum"):
        evaluate(None,None,b"{}", "0"*64)

def test_prior_brier_and_logloss_use_same_observed_validation_labels():
    np = pytest.importorskip("numpy")
    pytest.importorskip("sklearn")
    from scripts.independent_model_tuning import scores
    class Model:
        classes_=[0,1]
        def predict_proba(self,x):return np.array([[.8,.2],[.2,.8]])
    result,_=scores(Model(),.5,[({},[0.],0),({},[1.],1)])
    assert result["brier"]==pytest.approx(.04)
    assert result["prior_brier"]==pytest.approx(.25)
    assert result["log_loss"]<result["prior_log_loss"]
    import json
    assert json.loads(json.dumps({"gate":result["brier"]<result["prior_brier"]}))=={"gate":True}
