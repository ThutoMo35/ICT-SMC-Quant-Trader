from datetime import datetime,timedelta,timezone
import pytest
from ict_smc_quant.ml_catalogue import supervised_unsupervised_review

UTC=timezone.utc
CUT=datetime(2025,1,1,tzinfo=UTC)
RES={"training_allowed":True,"workers":1,"memory_bytes":2**30,"batch_size":32}
def rows(n,start):
    return [({"signal_available_at":start+timedelta(hours=i),"at":start+timedelta(hours=i,minutes=5)},
             [float(i%5),float(i%2),float((i*17)%11)],i%2) for i in range(n)]
def test_supervised_and_unsupervised_on_matched_rows():
    pytest.importorskip("sklearn")
    train=rows(120,CUT-timedelta(days=10));test=rows(40,CUT)
    result=supervised_unsupervised_review(train,test,cutoff=CUT,resources=RES)
    assert result["execution_authorized"] is False and result["promotion_allowed"] is False
    assert set(result["supervised"])=={"svm","knn","neural_network","logistic_regression"}
    assert "brier" not in result["supervised"]["svm"]["score"]
    assert sum(result["unsupervised"]["test_cluster_counts"])==40
    assert result["hybrid"]["score"]["brier"]>=0
def test_review_rejects_unresolved_labels_and_bad_scope():
    pytest.importorskip("sklearn")
    train=rows(120,CUT-timedelta(days=10));test=rows(40,CUT)
    train[-1][0]["at"]=CUT-timedelta(hours=24)
    with pytest.raises(ValueError,match="unresolved"):
        supervised_unsupervised_review(train,test,cutoff=CUT,resources=RES)
    assert supervised_unsupervised_review([],[],cutoff=CUT,resources={})["status"]=="deferred_resource_limits"
