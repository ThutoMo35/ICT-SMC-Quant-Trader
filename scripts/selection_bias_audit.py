"""Re-run prior-viewed BTC 2022 H2 strategy/weekday trial family."""
import argparse,json
from collections import defaultdict
from datetime import datetime,timezone,timedelta
from math import expm1
from pathlib import Path
from protected_horizon_validation import load
from ict_smc_quant.weekday_strategy import evaluate_period, ALL_RULES
from ict_smc_quant.paper_attribution import digest, python_source_sha256
from ict_smc_quant.trial_family import make_plan, make_receipt, review_family

START=datetime(2022,7,1,tzinfo=timezone.utc);END=datetime(2023,1,1,tzinfo=timezone.utc)

def run(folder, *, plan_output=None):
    bars,funding,sources=load(folder,"BTCUSDT",START,END,interval="15m")
    # All evaluated rule × weekday filters, not just the unrestricted winners.
    keys={f"{rule}:{day}":(rule,day) for rule in ALL_RULES for day in ("ALL",*range(7))}
    days=[(START+timedelta(days=i)).date().isoformat() for i in range((END-START).days)]
    costs=dict(selection_cost_bps=20,other_costs_bps=[6,12],other_costs_role="fixed_friction_sensitivity_not_selection",
               funding="absolute archived funding charge",basis="closed-risk-capped proxy")
    plan=make_plan(trials={k:digest([v,python_source_sha256(),costs]) for k,v in keys.items()},
        baseline_id="fixed_no_trade",baseline_config_sha256=digest("fixed_no_trade"),
        days=days,source_sha256=digest(sources),split_sha256=digest([START,END,"prior-viewed development"]),
        cost_sha256=digest(costs),registered_at=datetime.now(timezone.utc),
        scope="BTCUSDT BINANCE_FUTURES_USDM 15m rule x CAT weekday 20bps net closed-risk-capped UTC daily proxy; prior-viewed development")
    # Persist the frozen registration before the first evaluation, not
    # merely next to the results. A crash leaves the plan for recovery.
    if plan_output is not None:
        with Path(plan_output).open("x",encoding="utf-8") as f:
            json.dump(plan,f,sort_keys=True,allow_nan=False);f.write("\n");f.flush()
            import os
            os.fsync(f.fileno())
    try:
        records=evaluate_period(bars,funding,start=START,end=END)
        evaluation_failure=None
    except (ValueError,ArithmeticError,TypeError,KeyError) as exc:
        records=None;evaluation_failure=type(exc).__name__
    receipts=[];counts={};sensitivity={}
    for trial,key in keys.items():
        if records is None or key not in records:
            # A batch error does not prove which individual trial ran.
            continue
        try:
            r=records[key];daily=defaultdict(float)
            for x in r:daily[x["at"].date().isoformat()]+=x["log_account_proxy"]["20"]
            if not set(daily)<=set(days):
                raise ValueError("trade closure outside registered grid")
            values={d:expm1(daily[d]) for d in days}
            stress={str(cost):sum(x["log_account_proxy"][str(cost)] for x in r) for cost in (6,12,20)}
            receipt=make_receipt(plan,trial,observations=values,status="complete",reason=None,
                          evidence_sha256=digest(r),completed_at=datetime.now(timezone.utc))
            receipts.append(receipt)
            counts[trial]=len(r)
            sensitivity[trial]=stress
        except (ValueError,ArithmeticError,TypeError,KeyError) as exc:
            receipts.append(make_receipt(plan,trial,observations={},status="failed",reason=type(exc).__name__,
                          evidence_sha256=digest([trial,type(exc).__name__]),completed_at=datetime.now(timezone.utc)))
    values={d:0. for d in days}
    receipts.append(make_receipt(plan,"fixed_no_trade",observations=values,status="complete",reason=None,
                    evidence_sha256=digest(values),completed_at=datetime.now(timezone.utc)))
    family=review_family(plan,receipts,as_of=datetime.now(timezone.utc))
    return dict(symbol="BTCUSDT",venue="BINANCE_FUTURES_USDM",bars=len(bars),funding_events=len(funding),
        period=[START.isoformat(),END.isoformat()],sources=sources,trade_counts=counts,friction_log_proxy=sensitivity,
        cost_bps=20,report=family["selection_bias"],family_plan=plan,family_receipts=receipts,family_review=family,
        batch_failure=evaluation_failure,prior_viewed_development=True,
        limitations="All evaluated rule x weekday variants at frozen 20bps; 6/12bps retained as fixed sensitivity, not tuned; no untouched holdout or actual NAV",
        execution_authorized=False,promotion_allowed=False)

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("folder",type=Path);p.add_argument("output",type=Path);a=p.parse_args()
    plan_path=a.output.with_suffix(a.output.suffix+".plan.json")
    a.output.write_text(json.dumps(run(a.folder,plan_output=plan_path),separators=(",",":"),allow_nan=False)+"\n")
