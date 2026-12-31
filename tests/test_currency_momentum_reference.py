from datetime import date,timedelta
from math import isclose
import csv
import io

import numpy as np
import pytest

from ict_smc_quant import currency_momentum_reference as m


def csv_bytes(rows):
    out=io.StringIO()
    writer=csv.writer(out)
    writer.writerow(["observation_date",*m.SERIES])
    writer.writerows(rows)
    return out.getvalue().encode()


def panel(start=date(1999,1,4),end=date(2001,3,31)):
    marks=[];i=0;d=start
    while d<=end:
        if d.weekday()<5:
            # Distinct trends plus independent deterministic variation.
            rates=tuple(float(np.exp(0.0005*(j-3)*i + .01*np.sin(i*.15+j*.6)+.003*np.cos(i*(.12+j*.015))))
                        for j in range(len(m.CURRENCIES)))
            marks.append(m.ReferenceMark(d,rates));i+=1
        d+=timedelta(days=1)
    return marks


def test_normalization_usd_per_currency_and_scope():
    rows=[["1999-01-04",1.2,1.5,.7,.6,120,2,1.25],
          ["1999-01-05",1.2,1.5,".",.6,120,2,1.25]]
    marks,info=m.read_reference(csv_bytes(rows))
    rates=dict(zip(m.CURRENCIES,marks[0].usd_prices))
    assert rates=={"AUD":.7,"CAD":.8,"CHF":.5,"EUR":1.2,"GBP":1.5,"JPY":1/120,"NZD":.6}
    assert info["missing_rows"]==1 and info["complete_rows"]==1
    with pytest.raises(ValueError):m.read_reference(csv_bytes([["2019-01-01",1,1,1,1,1,1,1]]))
    with pytest.raises(ValueError):m.read_reference(csv_bytes([["2007-01-01",1,1,1,1,1,1,1]]))
    with pytest.raises(ValueError):m.read_reference(csv_bytes([rows[0],rows[0]]))
    with pytest.raises(ValueError):m.read_reference(csv_bytes([["1999-01-04",0,1,1,1,1,1,1]]))
    with pytest.raises(ValueError):m.read_reference(csv_bytes([["1999-01-04",1,1,"nan",1,1,1,1]]))
    # Reject malformed numeric data even when another currency is missing.
    with pytest.raises(ValueError):m.read_reference(csv_bytes([["1999-01-04",1,1,".",1,1,"bad",1]]))


def test_rank_and_time_series_weights_are_neutral_and_no_arbitrary_cut_tie():
    weights=m.rank_weights([1,2,3,4,5,6,7])
    assert weights==(-.25,-.25,0.,0.,0.,.25,.25)
    assert m.rank_weights([1,2,2,4,5,6,7]) is None
    assert m.rank_weights([1,2,3,4,5,6,6])==weights
    assert m.time_series_weights([1]*7) is None
    w=m.time_series_weights([-1,-1,0,1,1,1,-1])
    assert abs(sum(w))<1e-12 and isclose(sum(abs(x) for x in w),1.)


def test_ex_ante_risk_matching_only_scales_down_and_preserves_no_signal():
    rng=np.random.default_rng(15)
    returns=rng.normal(0,.01,(63,7))*np.arange(1,8)
    w={"a":(.5,-.5,0.,0.,0.,0.,0.),"b":(0.,0.,0.,0.,0.,.5,-.5),"cash":None}
    result=m.match_risk(w,returns)
    assert result["cash"] is None
    a,b=result["a"],result["b"]
    assert isclose(a["matched_vol"],b["matched_vol"],rel_tol=1e-10)
    assert all(x["gross"]<=1+1e-12 and abs(x["usd_net"])<1e-12 for x in (a,b))
    with pytest.raises(ValueError):m.match_risk({"a":(1,0,0,0,0,0,0)},returns)
    with pytest.raises(ValueError):m.match_risk(w,np.zeros((63,7)))


def test_frozen_episode_causality_costs_and_nonoverlap():
    rows=panel()
    r=m.replay_month(rows,year=2000,month=4)
    assert r["status"]=="complete"
    at=date.fromisoformat(r["entry"]);signal=date.fromisoformat(r["signal"]);end=date.fromisoformat(r["exit"])
    assert 10 <= (at-signal).days <=17
    assert m.replay_month(rows,year=2000,month=5)["entry"]==r["exit"]
    future=[m.ReferenceMark(x.day,tuple(v*1.03 for v in x.usd_prices)) if x.day>signal else x for x in rows]
    changed=m.replay_month(future,year=2000,month=4)
    for key in m.ARMS:
        a,b=r["arms"][key],changed["arms"][key]
        assert a["weights"]==b["weights"] and a["matched_vol"]==b["matched_vol"]
        if a["status"]=="active":
            assert isclose(a["base"]["roundtrip_cost"],a["gross"]*.0012)
            assert isclose(a["base"]["carry_cost"],a["gross"]*.0001*(end-at).days)
            assert isclose(a["stress"]["roundtrip_cost"],2*a["base"]["roundtrip_cost"])
            assert isclose(a["stress"]["net"],a["base"]["net"]-a["base"]["roundtrip_cost"]-a["base"]["carry_cost"])
    assert r["execution_authorized"] is False


def test_missing_and_gap_excluded_not_zero_and_no_overlap_epochs():
    rows=panel()
    stripped=[x for x in rows if not date(2000,4,15)<=x.day<=date(2000,4,19)]
    r=m.replay_month(stripped,year=2000,month=4)
    assert r["status"]=="incomplete" and r["arms"]=={}
    gap=[x for x in rows if not date(1999,6,1)<=x.day<=date(1999,6,15)]
    assert m.replay_month(gap,year=2000,month=4)["status"]=="incomplete"
    with pytest.raises(ValueError):m.replay_month(rows,year=2007,month=3)


def test_summary_preserves_all_planned_months_and_uses_shared_controls():
    rows=panel()
    results=m.evaluate(rows)
    assert len(results)==len(m.planned_months())
    assert any(x["status"]=="complete" for x in results)
    assert any(x["status"]=="incomplete" for x in results)
    report=m.summarize(results)
    assert report["planned"]==len(results) and report["complete"]+report["incomplete"]==len(results)
    assert set(report["metrics"]["base"])==set(m.ARMS)
    assert len(report["paired"]["contrasts"])==12
    assert report["paired"]["critical_bps"] is None and not report["statistical_qualification"]
    assert report["annualized_metrics"] is None and report["execution_authorized"] is False
    with pytest.raises(ValueError):m.summarize(results[:-1])


def test_shared_year_bootstrap_deterministic_and_full_family():
    rows=panel(date(1999,1,4),date(2006,5,19))+panel(date(2009,2,2),date(2018,12,31))
    results=m.evaluate(rows)
    a=m.summarize(results);b=m.summarize(results)
    assert a==b and a["paired"]["draws"]==5000
    assert a["paired"]["year_blocks"]>=10
    assert len(a["paired"]["contrasts"])==12
    assert not a["statistical_qualification"] and not a["promotion_allowed"]
    for row in results:
        if row["status"]!="complete":continue
        h,rev=(row["arms"][k] for k in ("rank_hybrid","reverse_hybrid"))
        assert h["status"]==rev["status"] and np.allclose(h["weights"],-np.array(rev["weights"]))
        assert isclose(h["gross"],rev["gross"],abs_tol=1e-12)
        assert isclose(h["gross_return"],-rev["gross_return"],abs_tol=1e-12)
        assert isclose(h["stress"]["roundtrip_cost"],rev["stress"]["roundtrip_cost"],abs_tol=1e-12)


def test_tampered_cost_risk_and_extreme_numeric_values_are_not_accepted():
    from copy import deepcopy
    rows=panel();results=m.evaluate(rows)
    idx=next(i for i,r in enumerate(results) if r["status"]=="complete")
    a=deepcopy(results)
    a[idx]["arms"]["fixed_balanced"]["base"]["net"]+=.1
    with pytest.raises(ValueError,match="costed"):m.summarize(a)
    b=deepcopy(results)
    b[idx]["arms"]["fixed_balanced"]["raw_vol"]*=2
    with pytest.raises(ValueError,match="active risk"):m.summarize(b)
    end=date.fromisoformat(results[idx]["exit"])
    extreme=[m.ReferenceMark(x.day,(1e308,)+x.usd_prices[1:]) if x.day==end else x for x in rows]
    # An absurd but finite reference price cannot produce an authorized result.
    result=m.replay_month(extreme,year=int(results[idx]["month"][:4]),month=int(results[idx]["month"][5:]))
    assert not result["execution_authorized"]
    # Underflow/overflow in a past lookback is recorded as incomplete, not a rank.
    signal=date.fromisoformat(results[idx]["signal"])
    signal_idx=next(i for i,x in enumerate(rows) if x.day==signal)
    pathological=list(rows)
    for i,value in ((signal_idx-63,1e-308),(signal_idx,1e308)):
        pathological[i]=m.ReferenceMark(rows[i].day,(value,)+rows[i].usd_prices[1:])
    result=m.replay_month(pathological,year=int(results[idx]["month"][:4]),month=int(results[idx]["month"][5:]))
    assert result["status"]=="incomplete" and result["reason"]=="unqualified_joint_risk" and not result["execution_authorized"]
