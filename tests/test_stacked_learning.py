from datetime import datetime,timedelta,timezone
import pytest
from ict_smc_quant.stacked_learning import Observation,fold_rows,fit_stack,evaluate_stack
T=datetime(2024,1,1,tzinfo=timezone.utc)
def rows(n,start=T):
    return [Observation(start+timedelta(hours=i),start+timedelta(hours=i,minutes=10),(float(i%11),float(i%2)),i%2) for i in range(n)]
def test_fold_never_uses_unresolved_or_boundary_label():
    data=rows(300)
    cut=T+timedelta(hours=150);end=T+timedelta(hours=200)
    a,b=fold_rows(data,cut,end)
    assert max(r.resolved_at for r in a)<cut-timedelta(hours=24)
    assert all(cut<=r.issued_at and r.resolved_at<end for r in b)
def test_stack_independent_and_dependent_lineage():
    pytest.importorskip("sklearn")
    data=rows(360)
    cuts=[T+timedelta(hours=i) for i in (150,220,290,360)]
    s=fit_stack(data,cuts)
    assert s.receipt["oof_examples"]==210
    assert len(s.receipt["dependency_plan"])==2
    assert len(s.receipt["model_cards"])==5
    result,p=evaluate_stack(s,rows(40,T+timedelta(hours=400)))
    assert len(p["stack"])==40 and not result["execution_authorized"]
    assert 0<=result["entropy_by_model"]["stack"]["mean_normalized_entropy"]<=1
    assert 0<=result["probability_disagreement"]["mean_normalized_js_disagreement"]<=1
    assert s.receipt["oof_probability_disagreement"]["calibration_verified"] is False
    with pytest.raises(ValueError,match="overlaps"):evaluate_stack(s,rows(40))
    s.meta.steps[-1][1].coef_[0][0]+=1
    with pytest.raises(ValueError,match="digest mismatch"):evaluate_stack(s,rows(40,T+timedelta(hours=400)))
