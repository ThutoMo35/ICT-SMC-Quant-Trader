"""Generate native check-only commissioning script from canonical risk primitives."""
from __future__ import annotations
import hashlib,json,math,secrets,time
from importlib.resources import files
from pathlib import Path
from .native_mt5_probe import NONCE,_safe_path,_validate_scope,TTL_SECONDS,MAX_RESPONSE_AGE
from .native_mt5_risk import _read
from .durable_risk import MAX_LIMITS
from .adaptive_exposure import POLICY

VERSION="ICTSMC_ADAPTIVE_V1"
SCRIPT="ICTSMC_NativeAdaptiveCheckProbe.mq5"
BLOCKED={"blocked_unavailable","blocked_account","blocked_inventory","blocked_inventory_risk_unavailable",
         "blocked_existing_stress_budget","blocked_existing_stop_risk","blocked_quote","blocked_contract",
         "blocked_candidate_valuation","blocked_gross_policy","blocked_margin","blocked_changed_before_check","blocked_autolot","blocked_volatility_unavailable"}
CHECKED={"check_passed","check_rejected","check_invalidated","check_projection_unavailable","check_unknown"}

def script_bytes():
    resources=files("ict_smc_quant").joinpath("resources")
    previous=resources.joinpath("ICTSMC_NativeRiskProbe.mq5").read_text(encoding="utf-8")
    common=previous[previous.index("const int MAX_ROWS"):previous.index("void OnStart()")]
    body=resources.joinpath("NativeAdaptiveBody.mqh").read_text(encoding="utf-8")
    for name,value in (("DAILY_FRACTION",MAX_LIMITS.daily_loss_fraction),("TRADE_FRACTION",MAX_LIMITS.trade_fraction),
        ("STRESS_FLOOR",POLICY.minimum_adverse_fraction),("ATR_MULTIPLIER",POLICY.atr_multiplier),("SPREAD_MULTIPLIER",POLICY.spread_multiplier),
        ("MAX_USED_MARGIN",POLICY.max_used_margin_fraction),("MIN_FREE_MARGIN",POLICY.minimum_free_margin_fraction),("UTILIZATION",POLICY.commissioning_utilization)):
        body=body.replace("__"+name+"__",str(value))
    return ('#property strict\n#property script_show_inputs\n#property version "1.00"\n'
            '#property description "Native demo hypothetical check only; no submission."\ninput string Challenge="";\n'
            +common+body).encode("utf-8")

def _names(common,nonce):
    if not isinstance(nonce,str) or not NONCE.fullmatch(nonce):raise ValueError("invalid challenge")
    return tuple(_safe_path(common/("ICTSMC_native_adaptive_"+nonce+x)) for x in (".req",".reply",".consumed"))

def prepare(common:Path,data_dir:Path,*,server:str,login:str,symbol:str,side:str,now=None):
    _validate_scope(server,login,symbol)
    if side not in {"buy","sell"}:raise ValueError("choose buy or sell for the hypothetical check")
    common=_safe_path(common,directory=True)
    directory=_safe_path(data_dir/"MQL5"/"Scripts",directory=True)
    path=_safe_path(directory/SCRIPT);raw=script_bytes()
    if path.exists():
        if not path.is_file() or path.stat().st_size!=len(raw) or path.read_bytes()!=raw:
            raise ValueError("existing different check script; refusing overwrite")
    else:
        with path.open("xb") as f:f.write(raw)
    nonce=secrets.token_hex(16);req,_,_=_names(common,nonce)
    with req.open("x",encoding="ascii",newline="\r\n") as f:
        f.write("\n".join((VERSION,nonce,server,login,symbol,side,str(int(time.time() if now is None else now))))+"\n")
    return {"status":"native_check_prepared","challenge":nonce,"script_path":str(path),"script_sha256":hashlib.sha256(raw).hexdigest(),
            "expires_in_seconds":TTL_SECONDS,"order_authority":False,"order_submitted":False}

def _parse_receipt(request,res,digest,nonce,*,now):
    if len(request)!=7 or len(res)!=12 or res[-1]!="END" or res[7]!="demo":raise ValueError("invalid check response")
    version,rnonce,server,login,symbol,side,issue=request
    _validate_scope(server,login,symbol)
    if version!=VERSION or rnonce!=nonce or res[:6]!=request[:6] or side not in {"buy","sell"}:raise ValueError("scope mismatch")
    issue=int(issue);observed=int(res[6]);now=int(time.time() if now is None else now)
    if not (0<=now-issue<=TTL_SECONDS and issue-5<=observed<=now+5 and now-observed<=MAX_RESPONSE_AGE):
        raise ValueError("expired or future check receipt")
    status=res[8]; ints=list(map(int,res[9].split("|")));nums=list(map(float,res[10].split("|")))
    if len(ints)!=10 or len(nums)!=22 or not all(map(math.isfinite,nums)):
        raise ValueError("invalid check fields")
    pos,orders,called,accepted,stable,code,last_error,age,mode,filling=ints
    equity,existing,candidate,aggregate,notional,leverage,lots,bid,ask,sl,tp,margin,free,projected_equity,existing_stress,candidate_stress,rate,dynamic_cap,max_lot,used_margin,free_margin,budget=nums
    if min(pos,orders)<0 or pos+orders>200 or {called,accepted,stable}-{0,1}:
        raise ValueError("invalid observation flags")
    if status not in BLOCKED|CHECKED or bool(called)!=(status in CHECKED) or bool(accepted)!=(status=="check_passed"):
        raise ValueError("contradictory check status")
    if status in BLOCKED and (stable or code!=-1 or last_error!=-1):raise ValueError("blocked check cannot report a broker response")
    if status=="blocked_existing_stress_budget" and not (equity>0 and budget>0 and existing_stress>=budget and math.isclose(budget,equity*MAX_LIMITS.daily_loss_fraction,rel_tol=1e-8)):
        raise ValueError("invalid existing stress block")
    if called:
        if not (equity>0 and 0<=existing and 0<candidate and math.isclose(aggregate,existing+candidate,rel_tol=1e-8,abs_tol=1e-8)
                and candidate/equity<=MAX_LIMITS.trade_fraction+1e-12 and aggregate/equity<MAX_LIMITS.daily_loss_fraction
                and 0<=existing_stress and 0<candidate_stress and existing_stress+candidate_stress<budget
                and math.isclose(budget,equity*MAX_LIMITS.daily_loss_fraction,rel_tol=1e-8)
                and rate>=POLICY.minimum_adverse_fraction and notional>=0 and 0<=leverage<=dynamic_cap+1e-10 and 0<lots<=max_lot
                and math.isclose(dynamic_cap,(notional+(budget-existing_stress)/rate)/equity,rel_tol=1e-8)
                and math.isclose(candidate_stress,(leverage*equity-notional)*rate,rel_tol=1e-7,abs_tol=1e-6)
                and 0<=used_margin and 0<=free_margin and used_margin+margin<=equity*POLICY.max_used_margin_fraction+1e-8
                and free_margin-margin>=equity*POLICY.minimum_free_margin_fraction-1e-8
                and 0<bid<=ask and 0<sl and 0<tp
                and ((side=="buy" and sl<bid<=ask<tp) or (side=="sell" and tp<bid<=ask<sl))
                and -2<=age<=5 and margin>=0 and mode in range(4) and filling in range(3) and code>=0):
            raise ValueError("invalid called-check gross gates")
        if status=="check_invalidated" and stable:raise ValueError("invalidated check cannot be stable")
        if status=="check_passed" and not (stable and code==0 and projected_equity>0 and free>=equity*POLICY.minimum_free_margin_fraction):
            raise ValueError("invalid passing response")
    result={"status":status,"demo":True,"account_match":True,"symbol":symbol,"side":side,"positions":pos,"pending_orders":orders,
            "equity":equity,"existing_gross_stop_loss":existing if existing>=0 else None,
            "existing_gross_notional":notional if notional>=0 else None,
             "projected_gross_leverage":leverage if leverage>=0 else None,"candidate_gross_stop_loss":candidate if candidate>=0 else None,
            "adaptive_stress_implied_gross_leverage_cap":dynamic_cap if dynamic_cap>=0 else None,
            "existing_volatility_stress_loss":existing_stress if existing_stress>=0 else None,
            "candidate_volatility_stress_loss":candidate_stress if candidate_stress>=0 else None,
            "candidate_adverse_move_fraction":rate if rate>=0 else None,
            "max_diagnostic_lot":max_lot if max_lot>=0 else None,"nominal_stress_budget":budget if budget>=0 else None,
            "observed_used_margin":used_margin if used_margin>=0 else None,"observed_free_margin":free_margin if free_margin>=0 else None,
            "strategy_execution_lot":0.0,"adaptive_policy_assumption":"unvalidated_diagnostic_only",
            "aggregate_gross_stop_loss":aggregate if aggregate>=0 else None,"lots":lots if lots>0 else None,
            "bid":bid if bid>0 else None,"ask":ask if ask>0 else None,"hypothetical_stop":sl if sl>0 else None,
            "hypothetical_target":tp if tp>0 else None,"candidate_margin_estimate":margin if margin>=0 else None,
            "check_called":bool(called),"broker_check_passed":bool(accepted),"check_retcode":code if called else None,
            "terminal_last_error":last_error if called else None,"observations_stable":bool(stable),
            "projected_free_margin":free if called else None,"projected_equity":projected_equity if called else None,
            "server_quote_age_seconds":age if called else None,"quote_freshness_utc_verified":False,
            "policy_day_verified":False,"official_baseline_verified":False,"evidence_type":"local_file_unattested",
            "receipt_sha256":digest,"broker_risk_authorized":False,"execution_authorized":False,
            "persistent_risk_reservation_created":False,"order_submitted":False,"fill_verified":False,"order_authority":False}
    return result

def verify(common:Path,nonce:str,*,now=None):
    common=_safe_path(common,directory=True);req,reply,used=_names(common,nonce)
    if used.exists():raise ValueError("challenge already consumed")
    request,_=_read(req);res,digest=_read(reply)
    result=_parse_receipt(request,res,digest,nonce,now=now)
    with used.open("x",encoding="ascii") as f:json.dump({"challenge":nonce,"receipt_sha256":digest,"order_authority":False},f)
    return result
