"""Predeclared covariance-risk reference review; not a trading strategy."""
from __future__ import annotations

from bisect import bisect_right
from datetime import date,timedelta
from collections import Counter
from hashlib import sha256
from math import isfinite,log,sqrt,fsum
from statistics import mean
from pathlib import Path

from .currency_momentum_reference import (CURRENCIES,planned_months,read_reference,
    _validated_panel,_mark_index,_next_month,_segment)
from .paper_attribution import canonical,digest
from .risk_advanced import covariance_shrinkage_review,shared_block_basic_lower_bounds

VERSION="fixed-currency-portfolio-variance-reference-v1"
SOURCE_SHA256="44da9e0922b8c2440cf080d08faaaefac4652f3cd23a71eaf7c59d10033cccaa"
PLAN_SHA256="93ad1b1289f4dadfbb3f177cc5b9b39928bf70a9c4d2ad456442c4452e715ea0"
SOURCE_CATALOG_RECEIPT="4bb81dd9e8f2343af6b08ba8a65ae3acf89f11fdba03993fe894d0d99212d6d8"
SOURCE_RETRIEVED_AT="2026-12-31T09:06:09Z"
TARGET=.005
BASKETS={
    "equal_long":{c:1/len(CURRENCIES) for c in CURRENCIES},
    "fixed_balanced":{c:.25 if c in ("EUR","GBP") else -.25 if c in ("JPY","CHF") else 0. for c in CURRENCIES},
    "aud_nzd_hedge":{c:.5 if c=="AUD" else -.5 if c=="NZD" else 0. for c in CURRENCIES},
}
METHODS=("sample","fixed_diagonal","ledoit_wolf")


def qlike(realized,forecast):
    """Gaussian quasi-loss for nonnegative proxy variance, positive forecast."""
    if (type(realized) not in (int,float) or type(forecast) not in (int,float)
            or not isfinite(realized) or not isfinite(forecast) or realized<0 or forecast<=0):
        raise ValueError("positive forecast and nonnegative proxy variance required")
    result=log(forecast)+realized/forecast
    if not isfinite(result):raise ValueError("unrepresentable variance loss")
    return result


def _incomplete(year,month,reason):
    return dict(month=f"{year:04d}-{month:02d}",status="incomplete",reason=reason,
                baskets={},execution_authorized=False)


def _replay(rows,days,year,month):
    if (year,month) not in planned_months():
        raise ValueError("month outside fixed variance reference schedule")
    i=_mark_index(days,year,month);j=_mark_index(days,*_next_month(year,month))
    if i is None or j is None or not 15<=j-i<=26:
        return _incomplete(year,month,"missing_or_incomplete_future_common_window")
    entry,exit=days[i],days[j]
    s=bisect_right(days,entry-timedelta(days=10))-1
    if s<63 or not 10<=(entry-days[s]).days<=17:
        return _incomplete(year,month,"insufficient_lagged_covariance_history")
    if _segment(days[s-63])!=_segment(exit):
        return _incomplete(year,month,"cross_segment_history_excluded")
    if (any((b-a).days>7 for a,b in zip(days[s-63:s],days[s-62:s+1]))
            or any((b-a).days>7 for a,b in zip(days[i:j],days[i+1:j+1]))):
        return _incomplete(year,month,"common_reference_gap")
    import numpy as np
    try:
        with np.errstate(over="raise",divide="raise",invalid="raise",under="raise"):
            training=np.asarray([m.usd_prices for m in rows[s-63:s+1]],dtype=float)
            future=np.asarray([m.usd_prices for m in rows[i:j+1]],dtype=float)
            X=training[1:]/training[:-1]-1.;Y=future[1:]/future[:-1]-1.
            paths={c:X[:,idx].tolist() for idx,c in enumerate(CURRENCIES)}
            baskets={}
            for name,weights in BASKETS.items():
                review=covariance_shrinkage_review(paths,weights=weights,target_daily_volatility=TARGET)
                if review["status"]!="computed_proxy_only" or review["sample_only_scale"] is None:
                    return _incomplete(year,month,"unqualified_covariance_window")
                v=dict(sample=review["sample_daily_variance"],
                       fixed_diagonal=review["fixed_diagonal_shrinkage_variance"],
                       ledoit_wolf=review["ledoit_wolf_variance"])
                if not all(type(x) is float and isfinite(x) and x>0 for x in v.values()):
                    return _incomplete(year,month,"zero_or_nonfinite_forecast_variance")
                w=np.asarray([weights[c] for c in CURRENCIES])
                realized=float(np.var(Y@w,ddof=1));vol=sqrt(realized)
                sample_scale=review["sample_only_scale"];down_scale=review["down_only_scale"]
                baskets[name]=dict(forecast_variances=v,realized_variance=realized,
                        losses={key:qlike(realized,value) for key,value in v.items()},
                        ledoit_wolf_fraction=review["ledoit_wolf_fraction"],
                        sample_rank=review["sample_rank"],ledoit_wolf_rank=review["ledoit_wolf_rank"],
                        sample_condition_number=review["sample_condition_number"],
                        ledoit_wolf_condition_number=review["ledoit_wolf_condition_number"],
                        sample_only_scale=sample_scale,down_only_scale=down_scale,
                        scaled_sample_volatility=vol*sample_scale,
                        scaled_down_only_volatility=vol*down_scale,
                        reference_usd_net=-fsum(weights.values()),
                        worst_alignment_volatility=review["worst_alignment_volatility"])
    except (ValueError,OverflowError,FloatingPointError):
        return _incomplete(year,month,"unqualified_numeric_window")
    return dict(month=f"{year:04d}-{month:02d}",status="complete",reason=None,entry=entry.isoformat(),
                exit=exit.isoformat(),signal=days[s].isoformat(),future_observations=j-i,
                segment=_segment(entry),baskets=baskets,execution_authorized=False)


def replay_month(marks,*,year,month):
    rows=_validated_panel(marks)
    return _replay(rows,[r.day for r in rows],year,month)


def evaluate(marks):
    rows=_validated_panel(marks);days=[r.day for r in rows]
    return [_replay(rows,days,*ym) for ym in planned_months()]


def _finite(value):
    return type(value) in (int,float) and isfinite(value)


def _validate_results(results):
    rows=list(results);expected=[f"{y:04d}-{m:02d}" for y,m in planned_months()]
    if len(rows)!=len(expected) or [r.get("month") for r in rows]!=expected:
        raise ValueError("missing, duplicated or unexpected planned window")
    complete=[];reasons=Counter();last_exit=None
    for r in rows:
        if r.get("execution_authorized") is not False:raise ValueError("reference not authority")
        if r.get("status")=="incomplete":
            if not r.get("reason") or r.get("baskets")!={}:raise ValueError("invalid incomplete window")
            reasons[r["reason"]]+=1;continue
        if r.get("status")!="complete" or r.get("reason") is not None or set(r.get("baskets",{}))!=set(BASKETS):
            raise ValueError("invalid complete window")
        e,x,s=(date.fromisoformat(r[k]) for k in ("entry","exit","signal"))
        if (e.strftime("%Y-%m")!=r["month"] or not 15<=e.day<=19 or not 15<=x.day<=19
                or (x.year,x.month)!=_next_month(e.year,e.month)
                or not 10<=(e-s).days<=17 or type(r["future_observations"]) is not int
                or not 15<=r["future_observations"]<=26 or _segment(s)!=_segment(x)
                or r.get("segment")!=_segment(e) or (last_exit is not None and e<last_exit)):
            raise ValueError("incompatible reference window dates")
        last_exit=x
        for name,b in r["baskets"].items():
            v=b["forecast_variances"];loss=b["losses"];z=b["realized_variance"]
            if (set(v)!=set(METHODS) or set(loss)!=set(METHODS) or not _finite(z) or z<0
                    or any(not _finite(v[k]) or v[k]<=0 or not _finite(loss[k])
                           or abs(loss[k]-qlike(z,v[k]))>1e-10 for k in METHODS)):
                raise ValueError("inconsistent reference variance losses")
            sample=min(1.,TARGET/sqrt(v["sample"]))
            down=min(sample,1.,TARGET/sqrt(max(v.values())))
            if (not _finite(b["sample_only_scale"]) or not _finite(b["down_only_scale"])
                    or abs(b["sample_only_scale"]-sample)>1e-12 or abs(b["down_only_scale"]-down)>1e-12
                    or not _finite(b["scaled_sample_volatility"]) or not _finite(b["scaled_down_only_volatility"])
                    or abs(b["scaled_sample_volatility"]-sqrt(z)*sample)>1e-12
                    or abs(b["scaled_down_only_volatility"]-sqrt(z)*down)>1e-12
                    or not _finite(b["reference_usd_net"])
                    or abs(b["reference_usd_net"]+fsum(BASKETS[name].values()))>1e-12
                    or not _finite(b["ledoit_wolf_fraction"]) or not 0<=b["ledoit_wolf_fraction"]<=1):
                raise ValueError("inconsistent down-only reference scale")
        complete.append(r)
    return complete,reasons


def summarize(results):
    rows,reasons=_validate_results(results)
    def avg(seq):
        v=list(seq);return mean(v) if v else None
    metrics={}
    for name in BASKETS:
        b=[r["baskets"][name] for r in rows]
        metrics[name]=dict(methods={key:dict(mean_qlike=avg(x["losses"][key] for x in b),
                mean_abs_volatility_error=avg(abs(sqrt(x["forecast_variances"][key])-sqrt(x["realized_variance"])) for x in b),
                underestimation_count=sum(x["forecast_variances"][key]<x["realized_variance"] for x in b))
                for key in METHODS},
            mean_ledoit_wolf_fraction=avg(x["ledoit_wolf_fraction"] for x in b),
            mean_sample_scale=avg(x["sample_only_scale"] for x in b),
            mean_down_only_scale=avg(x["down_only_scale"] for x in b),
            reduced_windows=sum(x["down_only_scale"]<x["sample_only_scale"]-1e-12 for x in b),
            sample_target_exceedances=sum(x["scaled_sample_volatility"]>TARGET for x in b),
            down_only_target_exceedances=sum(x["scaled_down_only_volatility"]>TARGET for x in b),
            mean_sample_scaled_volatility=avg(x["scaled_sample_volatility"] for x in b),
            mean_down_only_scaled_volatility=avg(x["scaled_down_only_volatility"] for x in b),
            max_down_only_scale=max((x["down_only_scale"] for x in b),default=None),
            singular_sample_windows=sum(x["sample_condition_number"] is None for x in b),
            singular_shrunk_windows=sum(x["ledoit_wolf_condition_number"] is None for x in b))
    keys=[(basket,method) for basket in BASKETS for method in METHODS if method!="sample"]
    vectors=[[r["baskets"][basket]["losses"]["sample"]-r["baskets"][basket]["losses"][method]
              for basket,method in keys] for r in rows]
    paired=shared_block_basic_lower_bounds([r["month"][:4] for r in rows],vectors,
                width=len(keys),minimum_observations=100,minimum_blocks=10,draws=5000,seed=17321)
    contrasts={f"{basket}:sample-minus-{method}":dict(mean=mu,lower=lo)
                for (basket,method),mu,lo in zip(keys,paired.pop("means"),paired.pop("lowers"))}
    paired["contrasts"]=contrasts
    return dict(version=VERSION,planned=len(planned_months()),complete=len(rows),incomplete=sum(reasons.values()),
                incomplete_reasons=dict(reasons),coverage=len(rows)/len(planned_months()),
                metrics=metrics,paired=paired,target_daily_volatility=TARGET,
                reference_only=True,publication_vintage_verified=False,
                statistical_qualification=False,promotion_allowed=False,execution_authorized=False)


def main(argv=None):
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source",type=Path,required=True)
    parser.add_argument("--plan",type=Path,required=True)
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args(argv)
    if (args.source.is_symlink() or args.source.stat().st_size>1_500_000
            or args.plan.is_symlink() or args.plan.stat().st_size>50_000 or args.output.exists()
            or sha256(args.plan.read_bytes()).hexdigest()!=PLAN_SHA256):
        raise ValueError("unsafe source, changed plan or existing result")
    raw=args.source.read_bytes()
    if sha256(raw).hexdigest()!=SOURCE_SHA256:
        raise ValueError("not the exact prior scoped development reference")
    marks,source=read_reference(raw);episodes=evaluate(marks)
    report=dict(plan_sha256=PLAN_SHA256,source=source,source_catalog_receipt_sha256=SOURCE_CATALOG_RECEIPT,
                source_retrieved_at=SOURCE_RETRIEVED_AT,prior_scoped_development_source=True,
                summary=summarize(episodes),episodes=episodes)
    report["receipt_sha256"]=digest(report)
    with args.output.open("x",encoding="utf-8") as f:f.write(canonical(report)+"\n")
    print(canonical({"receipt_sha256":report["receipt_sha256"],"summary":report["summary"]}))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
