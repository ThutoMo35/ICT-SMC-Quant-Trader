from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from scripts.protected_meta_validation import eligible_rows, fit_past_only, GAP

UTC=timezone.utc

def test_features_are_prefix_invariant_and_label_net_cost():
    t=datetime(2021,1,1,tzinfo=UTC)
    bars=[SimpleNamespace(close=100+i*.1+(i%4)*.03) for i in range(500)]
    r={"signal_index":450,"direction":1,"signal_available_at":t,
       "at":t+timedelta(hours=5),"log_account_proxy":{"20":-.001}}
    a=eligible_rows(bars[:451],[r])
    b=eligible_rows(bars,[r])
    assert a==b and len(a)==1 and a[0][2]==0
    assert eligible_rows(bars,[dict(r,signal_index=4)])==[]

def test_model_purges_all_unresolved_labels_and_gap_before_fit():
    import pytest
    pytest.importorskip("sklearn")
    cutoff=datetime(2021,7,1,tzinfo=UTC)
    rows=[]
    for i in range(120):
        stamp=cutoff-timedelta(days=40,hours=i)
        rows.append(({"signal_available_at":stamp,"at":stamp+timedelta(hours=8)},
                     [float(i%3)]*8,i%2))
    # These examples could change the training distribution, but are unavailable.
    rows.extend([({"signal_available_at":cutoff-timedelta(days=3),"at":cutoff-GAP},[100.]*8,1)]*100)
    rows.extend([({"signal_available_at":cutoff,"at":cutoff+timedelta(hours=1)},[100.]*8,1)]*100)
    model,n,prior=fit_past_only(rows,cutoff)
    assert n==120 and prior==.5
    assert list(model.classes_)==[0,1]
