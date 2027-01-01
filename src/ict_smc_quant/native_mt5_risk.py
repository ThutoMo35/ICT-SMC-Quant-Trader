"""Native MQL5 local risk observations; deliberately not an execution gate."""
from __future__ import annotations
import hashlib,json,math,re,secrets,stat,time
from importlib.resources import files
from pathlib import Path

from .native_mt5_probe import NativeDiagnosticError,_safe_path,_validate_scope,NONCE,TTL_SECONDS,MAX_RESPONSE_AGE

VERSION="ICTSMC_RISK_V1"
SCRIPT="ICTSMC_NativeRiskProbe.mq5"
MAX_ROWS=200
MAX_BYTES=262144
STATUSES={"known","missing_stop","stop_not_protective","quote_unavailable","calculation_failed","unsupported_type"}

def _names(common,nonce):
    if not isinstance(nonce,str) or not NONCE.fullmatch(nonce):
        raise NativeDiagnosticError("invalid challenge")
    return tuple(_safe_path(common/("ICTSMC_native_risk_"+nonce+x)) for x in (".req",".reply",".consumed"))

def _read(path):
    path=_safe_path(path)
    st=path.stat()
    if not stat.S_ISREG(st.st_mode) or st.st_size>MAX_BYTES:
        raise NativeDiagnosticError("invalid native file")
    with path.open("rb") as f:
        raw=f.read(MAX_BYTES+1)
    if len(raw)>MAX_BYTES:
        raise NativeDiagnosticError("oversized native file")
    return raw.decode("ascii").splitlines(),hashlib.sha256(raw).hexdigest()

def prepare(common:Path,data_dir:Path,*,server:str,login:str,now=None):
    _validate_scope(server,login,"ACCOUNT")
    common=_safe_path(common,directory=True)
    directory=_safe_path(data_dir/"MQL5"/"Scripts",directory=True)
    script=_safe_path(directory/SCRIPT)
    raw=files("ict_smc_quant").joinpath("resources",SCRIPT).read_bytes()
    if script.exists():
        if not script.is_file() or script.stat().st_size!=len(raw) or script.read_bytes()!=raw:
            raise NativeDiagnosticError("existing different native risk script; refusing overwrite")
    else:
        with script.open("xb") as f:f.write(raw)
    nonce=secrets.token_hex(16)
    req,_,_=_names(common,nonce)
    with req.open("x",encoding="ascii",newline="\r\n") as f:
        f.write("\n".join((VERSION,nonce,server,login,str(int(time.time() if now is None else now))))+"\n")
    return {"status":"risk_probe_prepared","challenge":nonce,"expires_in_seconds":TTL_SECONDS,
            "script_path":str(script),"script_sha256":hashlib.sha256(raw).hexdigest(),"order_authority":False}

def _finite(*values):
    result=tuple(map(float,values))
    if not all(math.isfinite(v) for v in result):
        raise NativeDiagnosticError("nonfinite native value")
    return result

def _parse_row(line):
    row=line.split("|")
    if len(row)!=14:raise NativeDiagnosticError("malformed inventory row")
    kind,ticket,symbol,side=row[:4]
    if kind not in {"P","O"} or not re.fullmatch(r"[1-9][0-9]{0,19}",ticket) or not re.fullmatch(r"[A-Za-z0-9_.#:+-]{1,80}",symbol):
        raise NativeDiagnosticError("invalid inventory identity")
    if side not in {"buy","sell","unsupported"} or row[11] not in STATUSES:
        raise NativeDiagnosticError("invalid inventory status")
    lots,entry,sl,tp,bid,ask=_finite(*row[4:10])
    tick=int(row[10]);status=row[11];initial,remaining=_finite(*row[12:])
    if not (lots>0 and entry>0 and sl>=0 and tp>=0 and initial>=0 and remaining>=0):
        raise NativeDiagnosticError("invalid inventory economics")
    has_quote=0<bid<=ask and tick>0
    if not has_quote and (bid!=0 or ask!=0 or tick!=0):
        raise NativeDiagnosticError("invalid native quote")
    if (side=="unsupported")!=(status=="unsupported_type"):
        raise NativeDiagnosticError("unsupported type/status mismatch")
    if status=="missing_stop" and sl!=0:
        raise NativeDiagnosticError("inconsistent missing stop")
    if status=="quote_unavailable" and (kind!="P" or has_quote):
        raise NativeDiagnosticError("inconsistent missing quote")
    if status=="known":
        mark=entry if kind=="O" else bid if side=="buy" else ask
        if (side not in {"buy","sell"} or sl<=0 or (kind=="P"and not has_quote)
            or (side=="buy"and sl>=mark) or (side=="sell"and sl<=mark)):
            raise NativeDiagnosticError("inconsistent known stop risk")
        if kind=="O" and abs(initial-remaining)>1e-8:
            raise NativeDiagnosticError("inconsistent pending risk")
    elif initial!=0 or remaining!=0:
        raise NativeDiagnosticError("unknown stop risk must not contain estimates")
    if sl<=0 and status not in {"missing_stop","unsupported_type"}:
        raise NativeDiagnosticError("missing protective stop")
    return (kind,ticket),{"kind":"position" if kind=="P" else "pending_order",
        "symbol":symbol,"side":side,"lots":lots,"entry":entry,"stop":sl or None,"target":tp or None,
        "bid":bid if has_quote else None,"ask":ask if has_quote else None,"risk_status":status,
        "gross_entry_stop_loss":initial if status=="known" else None,
        "gross_remaining_stop_loss":remaining if status=="known" else None}

def verify(common:Path,nonce:str,*,now=None):
    common=_safe_path(common,directory=True)
    req,reply,used=_names(common,nonce)
    if used.exists():raise NativeDiagnosticError("challenge already consumed")
    request,_=_read(req);res,digest=_read(reply)
    if len(request)!=5 or len(res)<16 or res[-1]!="END":raise NativeDiagnosticError("incomplete native risk observation")
    version,rnonce,server,login,issue=request
    _validate_scope(server,login,"ACCOUNT")
    if version!=VERSION or rnonce!=nonce or res[:4]!=[VERSION,nonce,server,login] or res[13]!="demo":
        raise NativeDiagnosticError("scope or demo mode mismatch")
    now=int(time.time() if now is None else now)
    observed=int(res[4]);issue=int(issue)
    if not (0<=now-issue<=TTL_SECONDS and issue-5<=observed<=now+5 and now-observed<=MAX_RESPONSE_AGE):
        raise NativeDiagnosticError("expired or future inventory receipt")
    if not re.fullmatch(r"[A-Z0-9]{2,12}",res[5]):raise NativeDiagnosticError("invalid account currency")
    balance,equity,margin,free_margin=_finite(*res[6:10])
    build,pos,orders=map(int,res[10:13])
    if build<=0 or margin<0 or min(pos,orders)<0 or pos+orders>MAX_ROWS or len(res)!=16+pos+orders:
        raise NativeDiagnosticError("inconsistent inventory counts")
    hist=res[14].split("|")
    if len(hist)!=9 or hist[0] not in {"0","1"}:raise NativeDiagnosticError("invalid history summary")
    hist_ok=hist[0]=="1"
    start,end,total,trades,adjustments,other=map(int,hist[1:7]);net,cash=_finite(*hist[7:])
    if min(start,end,total,trades,adjustments,other)<0 or total!=trades+adjustments+other:
        raise NativeDiagnosticError("invalid history counts")
    if hist_ok and not (0<start<=end and end-start<=86400 and total<=10000):
        raise NativeDiagnosticError("invalid server-day bounds")
    if not hist_ok and (total or net or cash):
        raise NativeDiagnosticError("inconsistent unavailable history")
    identities=set();items=[]
    for line in res[15:-1]:
        key,item=_parse_row(line)
        if key in identities:raise NativeDiagnosticError("duplicate ticket in inventory")
        identities.add(key);items.append(item)
    if sum(kind=="P" for kind,_ in identities)!=pos or sum(kind=="O" for kind,_ in identities)!=orders:
        raise NativeDiagnosticError("inventory type counts mismatch")
    known=[item for item in items if item["risk_status"]=="known"]
    complete=len(known)==len(items)
    gross=sum(item["gross_remaining_stop_loss"] for item in known)
    initial=sum(item["gross_entry_stop_loss"] for item in known)
    if not math.isfinite(gross) or not math.isfinite(initial):
        raise NativeDiagnosticError("invalid aggregate risk")
    risk_pct=100*gross/equity if complete and equity>0 else None
    if risk_pct is not None and not math.isfinite(risk_pct):raise NativeDiagnosticError("invalid percentage")
    result={"status":"native_demo_risk_observed","account_match":True,"demo":True,"terminal_build":build,
            "currency":res[5],"balance":balance,"equity":equity,"margin":margin,"free_margin":free_margin,
            "positions":pos,"pending_orders":orders,"known_estimates":len(known),"unknown_estimates":len(items)-len(known),
            "missing_stop_count":sum(item["stop"] is None for item in items),
            "known_gross_remaining_stop_loss":gross,"gross_remaining_stop_loss":gross if complete else None,
            "gross_entry_stop_loss":initial if complete else None,
            "gross_remaining_pct_equity":risk_pct,
            "inventory":items,"server_day_history":{"available":hist_ok,"server_start":start if hist_ok else None,
            "server_end":end if hist_ok else None,"deal_count":total if hist_ok else None,
            "trading_deals":trades if hist_ok else None,"adjustments":adjustments if hist_ok else None,
            "other_deals":other if hist_ok else None,"observed_trading_net":net if hist_ok else None,
            "observed_cash_adjustments":cash if hist_ok else None,"policy_day_verified":False},
            "snapshot_consistent_reported":True,"quote_freshness_verified":False,
            "cost_gap_coverage_complete":False,"official_baseline_verified":False,"broker_risk_ledger_reconciled":False,
            "persistent_risk_reservation_created":False,"evidence_type":"local_file_unattested","receipt_sha256":digest,
            "execution_authorized":False,"order_authority":False}
    with used.open("x",encoding="ascii") as f:
        json.dump({"challenge":nonce,"response_sha256":digest,"order_authority":False},f)
    return result
