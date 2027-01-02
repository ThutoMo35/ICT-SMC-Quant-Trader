"""Content-addressed development trial-family review; no promotion authority.

The register is caller-supplied, not an independently timestamped global
research ledger. Missing/failed variants never disappear from its count.
"""
from datetime import date, datetime, timezone
from itertools import groupby
from math import ceil, fsum, isfinite
from random import Random
import re

from .paper_attribution import canonical, digest, _time
from .validation import selection_bias_report
from .signal_metrics import forecast_error_breadth

_HASH = re.compile(r"[a-f0-9]{64}")
_PLAN = "trial-family-plan-v1"
_RESULT = "trial-family-result-v1"
_DRAWS = 5000
_SEED = 17321
_MAX_DAYS = 512
_MAX_TRIALS = 192


def _sha(x):
    return isinstance(x,str) and _HASH.fullmatch(x) is not None


def _id(x):
    return isinstance(x,str) and 0<len(x)<=128 and x.strip()==x


def _stamp(x):
    if not isinstance(x,datetime) or x.utcoffset() is None or x.utcoffset().total_seconds()!=0:
        raise ValueError("explicit UTC timestamp required")
    return x.isoformat()


def _days(x):
    if not isinstance(x,list) or not 2<=len(x)<=_MAX_DAYS:
        raise ValueError("invalid bounded daily grid")
    try:
        parsed=[date.fromisoformat(d) for d in x]
    except (ValueError,TypeError) as exc:
        raise ValueError("invalid daily grid") from exc
    if x!=[d.isoformat() for d in parsed] or any(a>=b for a,b in zip(parsed,parsed[1:])):
        raise ValueError("noncanonical or unordered daily grid")
    return parsed


def make_plan(*,trials,baseline_id,baseline_config_sha256,days,source_sha256,
              split_sha256,cost_sha256,registered_at,scope):
    """Freeze a full candidate list and fixed non-selected reference before evaluation."""
    if type(trials) is not dict:
        raise ValueError("named trial mapping required; duplicate input pairs are not accepted")
    body=dict(schema=_PLAN,trials=dict(trials),baseline_id=baseline_id,
              baseline_config_sha256=baseline_config_sha256,days=list(days),
              source_sha256=source_sha256,split_sha256=split_sha256,cost_sha256=cost_sha256,
              registered_at=_stamp(registered_at),scope=scope,
              development_only=True,execution_authorized=False,promotion_allowed=False)
    plan=dict(body,plan_id=digest(body))
    verify_plan(plan)
    return plan


def verify_plan(plan):
    try:
        b=dict(plan);key=b.pop("plan_id")
        if (set(b)!={"schema","trials","baseline_id","baseline_config_sha256","days","source_sha256",
                    "split_sha256","cost_sha256","registered_at","scope","development_only",
                    "execution_authorized","promotion_allowed"}
                or b["schema"]!=_PLAN or key!=digest(b) or b["development_only"] is not True
                or b["execution_authorized"] is not False or b["promotion_allowed"] is not False
                or not isinstance(b["scope"],str) or not 0<len(b["scope"].strip())<=1024
                or type(b["trials"]) is not dict or not 2<=len(b["trials"])<=_MAX_TRIALS
                or not all(_id(k) and _sha(v) for k,v in b["trials"].items())
                or not _id(b["baseline_id"]) or b["baseline_id"] in b["trials"]
                or not all(_sha(b[k]) for k in ("baseline_config_sha256","source_sha256","split_sha256","cost_sha256"))):
            raise ValueError("invalid family plan")
        _days(b["days"]);_time(b["registered_at"])
    except (KeyError,TypeError,AttributeError,OverflowError) as exc:
        raise ValueError("invalid family plan") from exc


def make_receipt(plan,trial_id,*,observations,status,reason,evidence_sha256,completed_at):
    verify_plan(plan)
    if type(observations) is not dict:
        raise ValueError("dated observation mapping required; duplicate input pairs are not accepted")
    config=plan["trials"].get(trial_id) if trial_id!=plan["baseline_id"] else plan["baseline_config_sha256"]
    body=dict(schema=_RESULT,plan_id=plan["plan_id"],trial_id=trial_id,configuration_sha256=config,
              observations=dict(observations),status=status,reason=reason,evidence_sha256=evidence_sha256,
              completed_at=_stamp(completed_at),execution_authorized=False,promotion_allowed=False)
    result=dict(body,receipt_id=digest(body))
    verify_receipt(plan,result)
    return result


def verify_receipt(plan,result):
    verify_plan(plan)
    try:
        b=dict(result);h=b.pop("receipt_id")
        config=(plan["baseline_config_sha256"] if b["trial_id"]==plan["baseline_id"]
                else plan["trials"].get(b["trial_id"]))
        t=_time(b["completed_at"])
        v=b["observations"]
        if (set(b)!={"schema","plan_id","trial_id","configuration_sha256","observations","status","reason",
                    "evidence_sha256","completed_at","execution_authorized","promotion_allowed"}
                or b["schema"]!=_RESULT or h!=digest(b) or b["plan_id"]!=plan["plan_id"]
                or not _sha(config) or b["configuration_sha256"]!=config or not _sha(b["evidence_sha256"])
                or t<=_time(plan["registered_at"]) or b["execution_authorized"] is not False
                or b["promotion_allowed"] is not False or type(v) is not dict
                or not set(v)<=set(plan["days"])
                or any(type(x) not in (float,int) or not isfinite(x) or not -1<x<=1e6 for x in v.values())
                or any(date.fromisoformat(d)>=t.date() for d in v)
                or b["status"] not in ("complete","failed","incomplete")
                or (b["status"]=="complete" and (set(v)!=set(plan["days"]) or b["reason"] is not None))
                or (b["status"]!="complete" and (not isinstance(b["reason"],str) or not b["reason"].strip()
                                                   or len(b["reason"])>512))):
            raise ValueError("invalid trial receipt")
    except (KeyError,TypeError,AttributeError,OverflowError) as exc:
        raise ValueError("invalid trial receipt") from exc


def _paired(days,paths,baseline):
    ids=sorted(paths);n=len(days)
    diffs={k:[(v-b)*10000 for v,b in zip(paths[k],baseline)] for k in ids}
    points={k:fsum(diffs[k])/n for k in ids}
    weeks=[]
    for _,group in groupby(range(n),key=lambda i:tuple(days[i].isocalendar()[:2])):
        idx=list(group)
        weeks.append((len(idx),[fsum(diffs[k][j] for j in idx) for k in ids]))
    w=len(weeks)
    enough=n>=100 and w>=20
    critical=None
    if enough:
        rng=Random(_SEED);max_errors=[]
        # Shared week draws preserve observed cross-trial dependence;
        # unstudentized simultaneous basic bootstrap in common bps units.
        for _ in range(_DRAWS):
            counts=[0]*w
            for i in range(w):counts[rng.randrange(w)]+=1
            denom=sum(c*block[0] for c,block in zip(counts,weeks))
            max_errors.append(max(fsum(c*block[1][j] for c,block in zip(counts,weeks))/denom-points[k]
                                  for j,k in enumerate(ids)))
        critical=max(0.,sorted(max_errors)[ceil(.95*_DRAWS)-1])
    return dict(status="descriptive_simultaneous_bootstrap" if enough else "insufficient_week_blocks",
                observations=n,weeks=w,method="shared_calendar_week_unstudentized_max_basic_bootstrap",
                familywise_confidence_nominal=.95,draws=_DRAWS if enough else 0,
                seed=_SEED,critical_bps=critical,
                contrasts={k:dict(mean_bps=points[k],familywise_lower_bps=None if critical is None else points[k]-critical)
                           for k in ids},
                statistical_qualification="unverified",promotion_allowed=False,execution_authorized=False)


def review_family(plan,receipts,*,as_of):
    """Keep all registered attempts, require identical dated paths before inference."""
    verify_plan(plan)
    stamp=_time(_stamp(as_of))
    if stamp<_time(plan["registered_at"]) or stamp>datetime.now(timezone.utc):
        raise ValueError("invalid family review clock")
    observed={}
    for r in receipts:
        verify_receipt(plan,r)
        if r["trial_id"] in observed or _time(r["completed_at"])>stamp:
            raise ValueError("duplicate or future trial receipt")
        observed[r["trial_id"]]=r
    all_ids=sorted([*plan["trials"],plan["baseline_id"]])
    statuses={k:observed[k]["status"] if k in observed else "missing" for k in all_ids}
    result=dict(schema="trial-family-review-v1",plan_id=plan["plan_id"],registered_trial_count=len(plan["trials"]),
                baseline_id=plan["baseline_id"],attempt_status=statuses,
                attempt_reasons={k:observed[k]["reason"] if k in observed else "no_receipt" for k in all_ids},
                receipt_ids={k:observed[k]["receipt_id"] for k in sorted(observed)},
                completed_trial_count=sum(statuses[k]=="complete" for k in plan["trials"]),
                status="unqualified_incomplete_family",selection_bias=None,effective_trial_breadth=None,
                paired=None,global_trial_denominator_verified=False,registration_independently_timestamped=False,
                independence_established=False,statistical_qualification="unverified",
                promotion_allowed=False,execution_authorized=False)
    if all(v=="complete" for v in statuses.values()):
        paths={k:[observed[k]["observations"][d] for d in plan["days"]] for k in sorted(plan["trials"])}
        baseline=[observed[plan["baseline_id"]]["observations"][d] for d in plan["days"]]
        breadth=forecast_error_breadth(zip(*paths.values()),max_columns=_MAX_TRIALS)
        # Absolute correlation breadth is auxiliary, never a reduced DSR trial count.
        result.update(status="diagnostic_only",selection_bias=selection_bias_report(paths),
                      effective_trial_breadth=breadth["effective_error_breadth"],
                      breadth_status=breadth["status"],measurable_trial_breadth=breadth["measurable_breadth"],
                      unmeasurable_trial_ids=[k for i,k in enumerate(paths) if i in (breadth["unmeasurable_columns"] or [])],
                      breadth_basis="absolute Pearson redundancy of aligned net returns, not independent trials",
                      paired=_paired(_days(plan["days"]),paths,baseline))
    return dict(result,review_id=digest(result))
