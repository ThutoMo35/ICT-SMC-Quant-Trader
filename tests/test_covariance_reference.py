from datetime import date,timedelta
from copy import deepcopy
import math

import numpy as np
import pytest

from ict_smc_quant import covariance_reference as c
from ict_smc_quant.currency_momentum_reference import ReferenceMark,CURRENCIES,planned_months


def marks(start=date(1999,1,4),end=date(2001,3,31),seed=91):
    rng=np.random.default_rng(seed);price=np.ones(7);rows=[]
    d=start
    while d<=end:
        if d.weekday()<5:
            price=price*(1+rng.normal(0,.009,7))
            rows.append(ReferenceMark(d,tuple(float(v) for v in price)))
        d+=timedelta(days=1)
    return rows


def test_reference_future_changes_cannot_change_past_forecast_or_scale():
    rows=marks()
    result=c.replay_month(rows,year=2000,month=4)
    assert result["status"]=="complete"
    signal=date.fromisoformat(result["signal"]);entry=date.fromisoformat(result["entry"])
    assert 10<=(entry-signal).days<=17 and 15<=result["future_observations"]<=26
    changed=[ReferenceMark(x.day,tuple(v*(1.02 if (x.day.day%2)==0 else .98) for v in x.usd_prices))
             if x.day>signal else x for x in rows]
    other=c.replay_month(changed,year=2000,month=4)
    for b in c.BASKETS:
        a,z=result["baskets"][b],other["baskets"][b]
        assert a["forecast_variances"]==z["forecast_variances"]
        assert a["down_only_scale"]==z["down_only_scale"]
        assert a["realized_variance"]!=z["realized_variance"]
        assert a["down_only_scale"]<=a["sample_only_scale"]<=1
        assert a["scaled_down_only_volatility"]<=a["scaled_sample_volatility"]
    assert result["execution_authorized"] is False


def test_shared_calendar_excluded_missing_data_and_no_zero_imputation():
    rows=marks()
    stripped=[x for x in rows if not date(2000,4,15)<=x.day<=date(2000,4,19)]
    result=c.replay_month(stripped,year=2000,month=4)
    assert result["status"]=="incomplete" and result["baskets"]=={}
    constant=[ReferenceMark(x.day,(1.,)+x.usd_prices[1:]) for x in rows]
    result=c.replay_month(constant,year=2000,month=4)
    assert result["status"]=="incomplete" and result["baskets"]=={}
    with pytest.raises(ValueError):c.replay_month(rows,year=2007,month=4)


def test_summary_requires_registered_grid_and_validates_down_only():
    rows=marks()
    result=c.evaluate(rows)
    assert len(result)==len(planned_months())
    s=c.summarize(result)
    assert s["complete"]+s["incomplete"]==s["planned"]
    assert len(s["paired"]["contrasts"])==6 and s["paired"]["critical"] is None
    assert not s["statistical_qualification"] and not s["execution_authorized"]
    with pytest.raises(ValueError):c.summarize(result[:-1])
    idx=next(i for i,x in enumerate(result) if x["status"]=="complete")
    result[idx]["baskets"]["equal_long"]["down_only_scale"]=1.1
    with pytest.raises(ValueError):c.summarize(result)


def test_qlike_is_loss_not_directional_forecast():
    realized=.0001
    assert c.qlike(realized,realized)<c.qlike(realized,.0002)
    assert c.qlike(0.,.0001)==pytest.approx(math.log(.0001))
    with pytest.raises(ValueError):c.qlike(realized,0.)
