"""Bound local adaptive check-only service. No brokerage dispatch or remote transport."""
from __future__ import annotations
import hashlib,os,secrets,time
from importlib.resources import files
from pathlib import Path

from .native_mt5_probe import NativeDiagnosticError,_safe_path,_validate_scope,NONCE
from .native_mt5_risk import _read
from .native_adaptive_check import script_bytes as manual_source, _names, verify, VERSION as CHECK_VERSION

VERSION="ICTSMC_SERVICE_V1"
SCRIPT="ICTSMC_NativeAdaptiveService.mq5"
SCOPE="ICTSMC_adaptive_service.scope"
HEARTBEAT="ICTSMC_adaptive_service.heartbeat"
QUEUE="ICTSMC_adaptive_service.queue"
MAX_WAIT=45

def _replace_once(text,old,new):
    if text.count(old)!=1:raise RuntimeError("native service source contract changed")
    return text.replace(old,new,1)

def script_bytes():
    source=manual_source().decode("utf-8")
    source=_replace_once(source,"#property script_show_inputs","#property service")
    source=_replace_once(source,'input string Challenge="";\n',"")
    source=_replace_once(source,"void OnStart()","void ProcessChallenge(string Challenge,string expected_login,string expected_server)")
    source=_replace_once(source,'||(side!="buy"&&side!="sell")||!Scope(login,server))',
        '||(side!="buy"&&side!="sell")||login!=expected_login||server!=expected_server||!Scope(login,server))')
    source=_replace_once(source,"Observation e;InitObservation(e);Check(login,server,symbol,side,e);",
        '''Observation e;InitObservation(e);
   long started=(long)GetTickCount64();
   for(int attempt=0;attempt<3;attempt++){
      InitObservation(e);Check(login,server,symbol,side,e);
      // Refresh only a changed preflight before a check call. Never retry a called check.
      if(e.called!=0||e.status!="blocked_changed_before_check"||!Scope(login,server)||
         (long)GetTickCount64()-started>=12000||IsStopped())break;
      Sleep(150);
   }''')
    return (source+"\n"+files("ict_smc_quant").joinpath("resources","NativeAdaptiveServiceLoop.mqh").read_text(encoding="utf-8")).encode()

def _scope(common):
    p=_safe_path(common/SCOPE)
    rows,_=_read(p)
    if len(rows)!=4 or rows[0]!=VERSION or not NONCE.fullmatch(rows[1]):
        raise NativeDiagnosticError("invalid service scope")
    _validate_scope(rows[2],rows[3],"ACCOUNT")
    return rows[1],rows[2],rows[3]

def install(common:Path,data_dir:Path,*,server:str,login:str):
    _validate_scope(server,login,"ACCOUNT")
    common=_safe_path(common,directory=True)
    mql=_safe_path(data_dir/"MQL5",directory=True)
    directory=_safe_path(mql/"Services");directory.mkdir(exist_ok=True)
    path=_safe_path(directory/SCRIPT);source=script_bytes()
    config=_safe_path(common/SCOPE)
    if config.exists():
        token,old_server,old_login=_scope(common)
        if (server,login)!=(old_server,old_login):
            raise NativeDiagnosticError("existing service bound to another account; stop and remove old scope explicitly")
    else:
        token=secrets.token_hex(16)
    if path.exists():
        if not path.is_file() or path.stat().st_size!=len(source) or path.read_bytes()!=source:
            raise NativeDiagnosticError("different service source exists; refusing overwrite")
    else:
        with path.open("xb") as f:f.write(source)
    if not config.exists():
        with config.open("x",encoding="ascii",newline="\r\n") as f:
            f.write("\n".join((VERSION,token,server,login))+"\n")
    return {"status":"native_service_installed","script_path":str(path),"script_sha256":hashlib.sha256(source).hexdigest(),
            "service_started":False,"order_authority":False}

def status(common:Path,*,now=None):
    common=_safe_path(common,directory=True)
    token,_,_=_scope(common)
    path=_safe_path(common/HEARTBEAT)
    try:rows,_=_read(path)
    except (OSError,UnicodeError,ValueError):
        return {"status":"service_not_ready","heartbeat_fresh":False,"order_authority":False}
    if len(rows)!=3 or rows[0]!=token or rows[2] not in {"ready","waiting_demo_scope"}:
        return {"status":"service_not_ready","heartbeat_fresh":False,"order_authority":False}
    now=time.time() if now is None else now
    try:age=now-int(rows[1])
    except ValueError:age=1e9
    fresh=-5<=age<=8
    return {"status":"service_ready" if fresh and rows[2]=="ready" else "service_not_ready",
            "heartbeat_fresh":fresh,"demo_scope_ready":fresh and rows[2]=="ready","order_authority":False}

def _publish(common,token,nonce):
    queue=_safe_path(common/QUEUE)
    tmp=_safe_path(common/("ICTSMC_adaptive_queue_"+nonce+".tmp"))
    with tmp.open("x",encoding="ascii",newline="\r\n") as f:f.write("\n".join((VERSION,token,nonce))+"\n")
    try:
        for i in range(10):
            try:
                os.replace(tmp,queue);return
            except PermissionError:
                if i==9:raise
                time.sleep(.05)
    finally:
        if tmp.exists():tmp.unlink()

def _prior_request_resolved(common,token,now):
    queue=_safe_path(common/QUEUE)
    if not queue.exists():return
    rows,_=_read(queue)
    if len(rows)!=3 or rows[0]!=VERSION or rows[1]!=token or not NONCE.fullmatch(rows[2]):
        raise NativeDiagnosticError("invalid prior service queue")
    req,reply,used=_names(common,rows[2])
    if used.exists():return
    request,_=_read(req)
    if len(request)!=7 or request[0]!=CHECK_VERSION or request[1]!=rows[2]:
        raise NativeDiagnosticError("invalid prior queued request")
    if now-int(request[-1])>900:return
    if reply.exists():raise NativeDiagnosticError("prior response unconsumed; verify its challenge before starting a new request")
    raise NativeDiagnosticError("prior request pending or interrupted; inspect it before starting another request")

def run(common:Path,*,symbol:str,side:str,wait_seconds:int=MAX_WAIT,clock=time.time,sleeper=time.sleep):
    """Publish exactly one fresh request; wait for native response; no blind retry."""
    if type(wait_seconds) is not int or not 1<=wait_seconds<=MAX_WAIT:raise NativeDiagnosticError("invalid wait interval")
    common=_safe_path(common,directory=True)
    token,server,login=_scope(common);_validate_scope(server,login,symbol)
    if side not in {"buy","sell"}:raise NativeDiagnosticError("invalid test side")
    if status(common,now=clock())["status"]!="service_ready":
        return {"status":"service_not_ready","order_authority":False,"order_submitted":False}
    # Single local producer lock: reject simultaneous runs, including interrupted requests.
    lock=_safe_path(common/"ICTSMC_adaptive_service.client_lock")
    nonce=secrets.token_hex(16)
    try:
        handle=lock.open("x",encoding="ascii")
    except FileExistsError as exc:raise NativeDiagnosticError("another or interrupted service request; inspect existing receipt before removing lock") from exc
    try:
        with handle as f:f.write(nonce)
        _prior_request_resolved(common,token,clock())
        req,reply,_=_names(common,nonce)
        with req.open("x",encoding="ascii",newline="\r\n") as f:
            f.write("\n".join((CHECK_VERSION,nonce,server,login,symbol,side,str(int(clock()))))+"\n")
        _publish(common,token,nonce)
        deadline=time.monotonic()+wait_seconds
        while time.monotonic()<deadline:
            if reply.exists():
                receipt=verify(common,nonce,now=clock())
                receipt["transport"]="native_background_service"
                return receipt
            sleeper(.25)
        return {"status":"service_response_timeout","challenge":nonce,"order_authority":False,"order_submitted":False,
                "guidance":"Inspect service Journal; no automatic retry. A native check may have been attempted."}
    finally:
        # Requests remain immutable; timeout isn't an order and must never trigger a retry on the same nonce.
        try:lock.unlink()
        except FileNotFoundError:pass
