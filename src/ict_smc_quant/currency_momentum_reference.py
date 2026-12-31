"""Fixed, non-routing currency-factor benchmark on indicative H.10 references.

Strictly development-only price comparisons, not execution/carry evidence or
a production trading strategy. Historical publication vintages unverified.
"""
from __future__ import annotations

from bisect import bisect_left, bisect_right
from collections import Counter
import csv
from dataclasses import dataclass, asdict
from datetime import date, datetime, timedelta, timezone
from hashlib import sha256
import io
from itertools import groupby
from math import ceil, expm1, fsum, isfinite, log1p
from random import Random
from statistics import mean
from pathlib import Path

from .currency import detect_pair
from .drawdown_stress import conditional_drawdown_at_risk
from .paper_attribution import canonical, digest
from .risk_metrics import ClosedTrade, performance_metrics

VERSION = "usd-neutral-currency-momentum-reference-v1"
SERIES = {"DEXUSEU":"EURUSD","DEXUSUK":"GBPUSD","DEXUSAL":"AUDUSD",
          "DEXUSNZ":"NZDUSD","DEXJPUS":"USDJPY","DEXSZUS":"USDCHF","DEXCAUS":"USDCAD"}
CURRENCIES = ("AUD","CAD","CHF","EUR","GBP","JPY","NZD")
SEGMENTS = ((date(1999,1,4),date(2006,5,19)),(date(2009,2,2),date(2018,12,31)))
MONTH_RANGES = (((2000,1),(2006,4)),((2010,1),(2018,11)))
ARMS = ("rank_fast","rank_slow","rank_hybrid","neutral_time_series","reverse_hybrid","fixed_balanced")
BASELINE = "fixed_balanced"
COSTS = {"base":(12,1),"stress":(24,2)}
DRAWS = 5000
SEED = 17321
MAX_BYTES = 1_500_000
SOURCE_ID = "FRED_H10_INDICATIVE_REFERENCE"
PLAN_SHA256 = "1b8083e8c7058f2c54ede83d3f3ace13bcb1a36f91ed5fa40669bb5f9285c5ba"


@dataclass(frozen=True, slots=True)
class ReferenceMark:
    day: date
    usd_prices: tuple[float,...]


def _segment(day):
    return next((i for i,(start,end) in enumerate(SEGMENTS) if start<=day<=end),None)


def read_reference(raw):
    """Strict bounded scoped CSV. Reject the upstream's extra-date rows."""
    if type(raw) is not bytes or not 0<len(raw)<=MAX_BYTES:
        raise ValueError("empty or oversized reference file")
    rows=csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))
    if rows.fieldnames is None or len(rows.fieldnames)!=len(SERIES)+1 or set(rows.fieldnames)!={"observation_date",*SERIES}:
        raise ValueError("unexpected H10 column scope")
    result=[];missing=0;total=0;previous=None
    for row in rows:
        if None in row or any(v is None for v in row.values()):
            raise ValueError("invalid CSV row width")
        day=date.fromisoformat(row["observation_date"])
        if day.isoformat()!=row["observation_date"] or _segment(day) is None or (previous is not None and day<=previous):
            raise ValueError("out-of-scope or nonchronological reference date")
        previous=day;total+=1;prices={};null=False
        if total>6000:
            raise ValueError("reference row limit")
        for field,symbol in SERIES.items():
            value=row[field]
            if value in ("","."):
                null=True;continue
            value=float(value)
            if not isfinite(value) or value<=0:
                raise ValueError("invalid indicative FX reference rate")
            base,quote=detect_pair(symbol,set(CURRENCIES)|{"USD"})
            if quote=="USD": code,normalized=base,value
            elif base=="USD": code,normalized=quote,1/value
            else:raise ValueError("reference must have USD leg")
            if not isfinite(normalized) or normalized<=0:
                raise ValueError("nonfinite normalized FX price")
            prices[code]=normalized
        if null:
            missing+=1;continue
        if day.weekday()>=5 or set(prices)!=set(CURRENCIES):
            raise ValueError("unexpected complete FX reference scope")
        result.append(ReferenceMark(day,tuple(prices[c] for c in CURRENCIES)))
    if not result:raise ValueError("no complete aligned observations")
    return result,dict(total_rows=total,complete_rows=len(result),missing_rows=missing,
                       source_sha256=sha256(raw).hexdigest(),source_id=SOURCE_ID,
                       first=result[0].day.isoformat(),last=result[-1].day.isoformat(),
                       reference_only=True,publication_vintage_verified=False,
                       scope=[list(map(str,x)) for x in SEGMENTS])


def planned_months():
    return tuple((year,month) for first,last in MONTH_RANGES
                 for year in range(first[0],last[0]+1) for month in range(1,13)
                 if first<=(year,month)<=last)


def _next_month(year,month):
    return (year+1,1) if month==12 else (year,month+1)


def _validated_panel(marks):
    rows=list(marks)
    if not 1<=len(rows)<=6000:raise ValueError("invalid reference panel size")
    prev=None
    for m in rows:
        if (type(m) is not ReferenceMark or type(m.day) is not date
                or m.day.weekday()>=5 or _segment(m.day) is None
                or (prev is not None and m.day<=prev)
                or type(m.usd_prices) is not tuple or len(m.usd_prices)!=len(CURRENCIES)
                or any(type(v) not in (int,float) or not isfinite(v) or v<=0 for v in m.usd_prices)):
            raise ValueError("invalid or unordered reference marks")
        prev=m.day
    return rows


def _scores(values):
    result=tuple(float(v) for v in values)
    if len(result)!=len(CURRENCIES) or not all(isfinite(v) for v in result):
        raise ValueError("invalid ranking scores")
    return result


def rank_weights(scores):
    """Equal USD leg weights; boundary ties abstain instead of arbitrary rank."""
    scores=_scores(scores)
    order=sorted(range(len(scores)),key=scores.__getitem__)
    if scores[order[1]]==scores[order[2]] or scores[order[-2]]==scores[order[-3]]:
        return None
    return tuple(.25 if i in order[-2:] else -.25 if i in order[:2] else 0.
                 for i in range(len(scores)))


def _midranks(scores):
    scores=_scores(scores);order=sorted(range(len(scores)),key=scores.__getitem__);ranks=[0.]*len(scores)
    for _,group in groupby(enumerate(order),key=lambda x:scores[x[1]]):
        items=list(group);rank=mean(i for i,_ in items)
        for _,j in items:ranks[j]=rank
    return ranks


def time_series_weights(scores):
    signs=[1 if v>0 else -1 if v<0 else 0 for v in _scores(scores)]
    center=mean(signs);w=[v-center for v in signs];gross=fsum(abs(v) for v in w)
    return tuple(v/gross for v in w) if gross>1e-12 else None


def match_risk(weights,returns):
    """Scale all active USD-neutral arms down to the smallest past volatility."""
    import numpy as np
    X=np.asarray(returns,dtype=float)
    if X.shape!=(63,len(CURRENCIES)) or not np.isfinite(X).all():
        raise ValueError("invalid trailing return covariance window")
    result={};vols={}
    for name,w in weights.items():
        if w is None:
            result[name]=None;continue
        w=_scores(w);gross=fsum(abs(v) for v in w)
        if not 0<gross<=1+1e-12 or abs(fsum(w))>1e-12:
            raise ValueError("non-neutral or excess gross reference portfolio")
        volatility=float(np.std(X@np.asarray(w),ddof=1))
        if not isfinite(volatility) or volatility<=1e-12:
            raise ValueError("active arm has unqualified ex-ante variance")
        vols[name]=(volatility,w)
    if not vols:
        raise ValueError("all reference arms inactive")
    target=min(v for v,_ in vols.values())
    for name,(vol,w) in vols.items():
        scale=min(1.,target/vol);matched=tuple(x*scale for x in w)
        result[name]=dict(weights=matched,scale=scale,raw_vol=vol,
                          matched_vol=float(np.std(X@np.asarray(matched),ddof=1)),
                          usd_net=-fsum(matched),gross=fsum(abs(v) for v in matched))
    return result


def _incomplete(year,month,reason):
    return dict(month=f"{year:04d}-{month:02d}",status="incomplete",reason=reason,arms={},
                execution_authorized=False)


def _mark_index(days,year,month):
    begin=date(year,month,15);i=bisect_left(days,begin)
    return i if i<len(days) and days[i]<=begin+timedelta(days=4) else None


def _replay(rows,days,year,month):
    if (year,month) not in planned_months():
        raise ValueError("month outside registered development schedule")
    i=_mark_index(days,year,month);j=_mark_index(days,*_next_month(year,month))
    if i is None or j is None or j<=i:
        return _incomplete(year,month,"missing_common_entry_or_exit")
    entry,exit=days[i],days[j]
    s=bisect_right(days,entry-timedelta(days=10))-1
    if s<252 or (entry-days[s]).days>17:
        return _incomplete(year,month,"missing_lagged_or_warmup_reference")
    if _segment(days[s-252])!=_segment(exit):
        return _incomplete(year,month,"cross_segment_history_excluded")
    if any((b-a).days>7 for a,b in zip(days[s-252:s],days[s-251:s+1])):
        return _incomplete(year,month,"lagged_reference_gap")
    import numpy as np
    p=np.asarray([m.usd_prices for m in rows[s-252:s+1]],dtype=float)
    try:
        with np.errstate(over="raise",divide="raise",invalid="raise",under="raise"):
            fast=np.log(p[-1]/p[-64]);slow=np.log(p[-1]/p[0])
            h=rank_weights([(a+b)/2 for a,b in zip(_midranks(fast),_midranks(slow))])
            fixed=tuple(.25 if c in ("EUR","GBP") else -.25 if c in ("JPY","CHF") else 0. for c in CURRENCIES)
            weights=dict(rank_fast=rank_weights(fast),rank_slow=rank_weights(slow),rank_hybrid=h,
                         neutral_time_series=time_series_weights(slow),
                         reverse_hybrid=None if h is None else tuple(-v for v in h),fixed_balanced=fixed)
            past=p[-63:]/p[-64:-1]-1.
            r=np.asarray(rows[j].usd_prices)/np.asarray(rows[i].usd_prices)-1.
            matched=match_risk(weights,past)
    except (FloatingPointError,ValueError):
        return _incomplete(year,month,"unqualified_joint_risk")
    arms={}
    holding_days=(exit-entry).days
    for name,review in matched.items():
        if review is None:
            arm=dict(status="no_signal",weights=[0.]*len(CURRENCIES),gross=0.,usd_net=0.,
                     scale=0.,raw_vol=None,matched_vol=None,gross_return=0.)
        else:
            arm=dict(status="active",**review,gross_return=fsum(w*float(v) for w,v in zip(review["weights"],r)))
            arm["weights"]=list(arm["weights"])
        for cost,(rt,carry) in COSTS.items():
            transaction=arm["gross"]*rt/10000;financing=arm["gross"]*carry*holding_days/10000
            net=arm["gross_return"]-transaction-financing
            if not isfinite(net) or net<=-1:
                return _incomplete(year,month,"invalid_reference_outcome")
            arm[cost]=dict(net=net,roundtrip_cost=transaction,carry_cost=financing)
        arms[name]=arm
    return dict(month=f"{year:04d}-{month:02d}",status="complete",reason=None,entry=entry.isoformat(),
                exit=exit.isoformat(),signal=days[s].isoformat(),holding_days=holding_days,
                segment=_segment(entry),arms=arms,execution_authorized=False)


def replay_month(marks,*,year,month):
    rows=_validated_panel(marks)
    return _replay(rows,[r.day for r in rows],year,month)


def evaluate(marks):
    rows=_validated_panel(marks);days=[r.day for r in rows]
    return [_replay(rows,days,*ym) for ym in planned_months()]


def _validate_results(results):
    rows=list(results)
    if len(rows)!=len(planned_months()) or [r.get("month") for r in rows]!=[f"{y:04d}-{m:02d}" for y,m in planned_months()]:
        raise ValueError("missing, duplicated or unexpected planned month")
    complete=[];reasons=Counter();last_exit=None
    for r in rows:
        if r.get("execution_authorized") is not False:
            raise ValueError("reference results must be advisory only")
        if r.get("status")=="incomplete":
            if not r.get("reason") or r.get("arms")!={}:raise ValueError("invalid incomplete episode")
            reasons[r["reason"]]+=1;continue
        if r.get("status")!="complete" or r.get("reason") is not None or set(r.get("arms",{}))!=set(ARMS):
            raise ValueError("inconsistent complete episode")
        e,x,s=(date.fromisoformat(r[k]) for k in ("entry","exit","signal"))
        if (e.strftime("%Y-%m")!=r["month"] or not 15<=e.day<=19 or not 15<=x.day<=19
                or (x.year,x.month)!=_next_month(e.year,e.month)
                or not 10<=(e-s).days<=17 or r["holding_days"]!=(x-e).days
                or _segment(s)!=_segment(x) or r.get("segment")!=_segment(e) or (last_exit is not None and e<last_exit)):
            raise ValueError("incompatible episode dates")
        last_exit=x;vols=[]
        for arm in r["arms"].values():
            w=_scores(arm["weights"]);g=fsum(abs(k) for k in w)
            if (abs(fsum(w))>1e-12 or g>1+1e-12
                    or not isfinite(arm["gross"]) or abs(g-arm["gross"])>1e-12
                    or not isfinite(arm["usd_net"]) or abs(arm["usd_net"]+fsum(w))>1e-12
                    or not isfinite(arm["gross_return"]) or arm["status"] not in ("active","no_signal")):
                raise ValueError("invalid reference arm")
            if arm["status"]=="no_signal":
                if g or arm["gross_return"] or arm["matched_vol"] is not None or arm["raw_vol"] is not None or arm["scale"]!=0:
                    raise ValueError("inconsistent abstention")
            else:
                if (not g or type(arm["scale"]) not in (int,float) or not 0<arm["scale"]<=1
                        or not isfinite(arm["matched_vol"]) or arm["matched_vol"]<=0
                        or not isfinite(arm["raw_vol"]) or arm["raw_vol"]<=0
                        or abs(arm["raw_vol"]*arm["scale"]-arm["matched_vol"])>1e-12):
                    raise ValueError("invalid active risk")
                vols.append(arm["matched_vol"])
            for cost,(rt,carry) in COSTS.items():
                d=arm[cost];t=g*rt/10000;f=g*carry*r["holding_days"]/10000
                if (not all(type(d[k]) in (float,int) and isfinite(d[k]) for k in ("net","roundtrip_cost","carry_cost"))
                        or abs(d["roundtrip_cost"]-t)>1e-12 or abs(d["carry_cost"]-f)>1e-12
                        or abs(d["net"]-(arm["gross_return"]-t-f))>1e-12 or d["net"]<=-1):
                    raise ValueError("inconsistent costed reference outcome")
        if not vols or max(vols)/min(vols)>1+1e-10:
            raise ValueError("unmatched active risk")
        complete.append(r)
    return complete,reasons


def _metrics(rows,name,cost):
    arms=[r["arms"][name] for r in rows];values=[a[cost]["net"] for a in arms]
    active=[ClosedTrade(a["gross_return"],spread_cost=a[cost]["roundtrip_cost"],
                        swap=a[cost]["carry_cost"],strategy_id=name)
            for a in arms if a["status"]=="active"]
    metric=performance_metrics(active,1.)
    risk=conditional_drawdown_at_risk(values,return_unit="simple_fraction") if len(values)>=20 else None
    return dict(complete_episodes=len(arms),active_episodes=len(active),abstained=len(arms)-len(active),
                mean_net_bps=mean(values)*10000 if values else None,
                active_win_rate=metric.win_rate,profit_factor=metric.profit_factor,
                profit_factor_status=metric.profit_factor_status,
                total_reference_cost=metric.total_costs,mean_gross_exposure=mean(a["gross"] for a in arms) if arms else None,
                compounded_reference_return=expm1(fsum(log1p(x) for x in values)) if values else None,
                closed_episode_max_drawdown=risk.max_drawdown if risk else None,
                cdar_95=risk.conditional_drawdown_at_risk if risk else None,
                annualized_metrics=None,execution_authorized=False)


def _paired(rows):
    contrasts=[(name,BASELINE) for name in ARMS if name!=BASELINE]+[("rank_hybrid","reverse_hybrid")]
    keys=[(cost,a,b) for cost in COSTS for a,b in contrasts]
    def vector(r):
        return [(r["arms"][a][cost]["net"]-r["arms"][b][cost]["net"])*10000 for cost,a,b in keys]
    blocks=[]
    for _,group in groupby(rows,key=lambda r:r["month"][:4]):
        vectors=[vector(r) for r in group]
        blocks.append((len(vectors),[fsum(v[i] for v in vectors) for i in range(len(keys))]))
    n=len(rows);k=len(blocks)
    means=[fsum(b[1][i] for b in blocks)/n if n else None for i in range(len(keys))]
    critical=None
    if n>=100 and k>=10:
        rng=Random(SEED);errors=[]
        for _ in range(DRAWS):
            sample=[blocks[rng.randrange(k)] for _ in range(k)]
            denom=sum(v[0] for v in sample)
            errors.append(max(fsum(v[1][i] for v in sample)/denom-means[i] for i in range(len(keys))))
        critical=max(0.,sorted(errors)[ceil(.95*DRAWS)-1])
    return dict(status="descriptive_simultaneous_year_bootstrap" if critical is not None else "insufficient_year_blocks",
                observations=n,year_blocks=k,draws=DRAWS if critical is not None else 0,seed=SEED,
                critical_bps=critical,nominal_familywise_confidence=.95,
                contrasts={f"{cost}:{a}-vs-{b}":dict(mean_bps=m,lower_bps=m-critical if critical is not None else None)
                           for (cost,a,b),m in zip(keys,means)},
                statistical_qualification=False,execution_authorized=False)


def summarize(results):
    rows,reasons=_validate_results(results)
    return dict(version=VERSION,planned=len(planned_months()),complete=len(rows),
                incomplete=sum(reasons.values()),incomplete_reasons=dict(reasons),
                coverage=len(rows)/len(planned_months()),metrics={cost:{a:_metrics(rows,a,cost) for a in ARMS} for cost in COSTS},
                paired=_paired(rows),annualized_metrics=None,statistical_qualification=False,
                reference_only=True,publication_vintage_verified=False,executable_prices_verified=False,
                promotion_allowed=False,execution_authorized=False)


def main(argv=None):
    """Run the one fixed development plan on caller's scoped bytes."""
    import argparse
    from .dataset_catalog import DatasetCatalog
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source",type=Path,required=True)
    parser.add_argument("--plan",type=Path,required=True)
    parser.add_argument("--retrieved-at",required=True)
    parser.add_argument("--state-dir",type=Path,required=True)
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args(argv)
    if (args.source.is_symlink() or args.source.stat().st_size>MAX_BYTES
            or args.plan.is_symlink() or args.plan.stat().st_size>MAX_BYTES
            or sha256(args.plan.read_bytes()).hexdigest()!=PLAN_SHA256 or args.output.exists()):
        raise ValueError("unsafe source, changed plan or pre-existing output")
    received=datetime.fromisoformat(args.retrieved_at)
    if received.utcoffset()!=timedelta(0) or received>datetime.now(timezone.utc):
        raise ValueError("explicit observed UTC retrieval time required")
    marks,source=read_reference(args.source.read_bytes())
    with DatasetCatalog(args.state_dir/"catalog"/"datasets.sqlite3",args.state_dir/"manifests") as catalog:
        if any(d["source_id"]==SOURCE_ID and d["source_sha256"]==source["source_sha256"] for d in catalog.list_datasets()):
            raise ValueError("existing catalog receipt; do not repeat this trial or overwrite evidence")
        ident=catalog.reserve(dataset_type="FX_DAILY_INDICATIVE_REFERENCE",instrument="USD_NEUTRAL_G7",
                              source_id=SOURCE_ID,source_sha256=source["source_sha256"],now=received)
        receipt=catalog.commit_ingestion(ident,rows=[dict(reference_date=m.day.isoformat(),**dict(zip(CURRENCIES,m.usd_prices))) for m in marks],
                  timestamps=[received]*len(marks),missing_interval_count=source["missing_rows"],write_parquet=False,
                  metadata=dict(reference_scope=source["scope"],timestamp_semantics="actual_retrieval_not_historical_availability",
                                publication_vintage_verified=False,units="USD_per_foreign_currency",
                                reference_data_not_executable=True,plan_sha256=PLAN_SHA256))
    episodes=evaluate(marks)
    report=dict(plan_sha256=PLAN_SHA256,source=source,retrieved_at=received.isoformat(),
                catalog_receipt=asdict(receipt),summary=summarize(episodes),episodes=episodes)
    report["receipt_sha256"]=digest(report)
    with args.output.open("x",encoding="utf-8") as f:f.write(canonical(report)+"\n")
    print(canonical({"receipt_sha256":report["receipt_sha256"],"source":source,"summary":report["summary"]}))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
