"""Scope-bound, read-only native MT5 market snapshots; raw server time, no execution."""
from __future__ import annotations
from pathlib import Path
from datetime import datetime, timezone
from importlib.resources import files
import hashlib,json,math,os,secrets,time
from .native_mt5_probe import NativeDiagnosticError,_safe_path,_validate_scope,NONCE,TTL_SECONDS,MAX_RESPONSE_AGE
from .native_mt5_risk import _read
from . import native_adaptive_service as service

VERSION="ICTSMC_MARKET_V1"
SCRIPT="ICTSMC_NativeAdaptiveMarketService.mq5"
HEARTBEAT="ICTSMC_market_service.heartbeat"
QUEUE="ICTSMC_market_service.queue"
PERIODS={"D1":(86400,320),"H4":(14400,160),"H1":(3600,160),"M30":(1800,160),"M15":(900,160),"M1":(60,160)}
MAX_WAIT=90

def script_bytes():
    source=service.script_bytes().decode()
    marker="void Heartbeat(string token,bool ready)"
    if source.count(marker)!=1:raise RuntimeError("native service source contract changed")
    body=files("ict_smc_quant").joinpath("resources","NativeMarketSnapshot.mqh").read_text(encoding="utf-8")
    source=source.replace(marker,body+"\n"+marker,1)
    source=service._replace_once(source,"Heartbeat(token,ready);last_beat=tick;","Heartbeat(token,ready);MarketHeartbeat(token,ready);last_beat=tick;")
    source=service._replace_once(source,'string last_nonce="";long last_beat=0;', 'string last_nonce="",last_market="";long last_beat=0;')
    source=service._replace_once(source,"      Sleep(500);",'''      if(Scope(login,server)){
         int m=FileOpen("ICTSMC_market_service.queue",FILE_READ|FILE_TXT|FILE_ANSI|FILE_COMMON,0,CP_UTF8);
         if(m!=INVALID_HANDLE){
            string mv=FileReadString(m),mt=FileReadString(m),mn=FileReadString(m);FileClose(m);
            if(mv=="ICTSMC_MARKET_V1"&&mt==token&&IsNonce(mn)&&mn!=last_market){
               last_market=mn;ProcessMarketSnapshot(mn,login,server);
               Heartbeat(token,Scope(login,server));MarketHeartbeat(token,Scope(login,server));last_beat=(long)GetTickCount64();
            }
         }
      }
      Sleep(500);''')
    return source.encode()

def install(common,data_dir):
    common=_safe_path(common,directory=True);service._scope(common)
    path=_safe_path(data_dir/"MQL5"/"Services"/SCRIPT)
    if not path.parent.is_dir():raise NativeDiagnosticError("existing native service directory required")
    raw=script_bytes()
    if path.exists():
        if not path.is_file() or path.stat().st_size!=len(raw) or path.read_bytes()!=raw:
            raise NativeDiagnosticError("different market service source exists; refusing overwrite")
    else:
        with path.open("xb") as f:f.write(raw)
    return {"status":"market_service_staged","script_path":str(path),"script_sha256":hashlib.sha256(raw).hexdigest(),
            "requires_stop_old_service_then_start_new":True,"order_authority":False}

def status(common,*,now=None):
    common=_safe_path(common,directory=True);token,_,_=service._scope(common)
    now=time.time() if now is None else now
    try:
        rows,_=_read(_safe_path(common/HEARTBEAT))
        fresh=len(rows)==4 and rows[:2]==[VERSION,token] and -5<=now-int(rows[2])<=8 and rows[3]=="ready"
    except (OSError,ValueError,UnicodeError):fresh=False
    ready=fresh and service.status(common,now=now)["status"]=="service_ready"
    return {"status":"market_service_ready" if ready else "market_service_not_ready",
            "native_market_heartbeat_fresh":fresh,"order_authority":False}

def _names(common,nonce):
    if not isinstance(nonce,str) or not NONCE.fullmatch(nonce):raise NativeDiagnosticError("invalid market challenge")
    return tuple(_safe_path(common/("ICTSMC_native_market_"+nonce+ext)) for ext in (".req",".reply",".consumed"))

def _finite(*values):
    out=tuple(map(float,values))
    if not all(map(math.isfinite,out)):raise NativeDiagnosticError("nonfinite market value")
    return out

def _parse_market(common,nonce,request,res,digest,*,now):
    if len(request)!=7 or len(res)<13 or res[-1]!="END" or res[9]!="demo" or res[:6]!=request[:6]:
        raise NativeDiagnosticError("invalid market response")
    version,rnonce,server,login,symbol,tf,issued=request
    _,expected_server,expected_login=service._scope(common)
    _validate_scope(server,login,symbol)
    if (version,rnonce,server,login)!=(VERSION,nonce,expected_server,expected_login) or tf not in PERIODS:
        raise NativeDiagnosticError("market scope mismatch")
    issue=int(issued);start,observed,server_now=map(int,res[6:9]);now=int(time.time() if now is None else now)
    if not (0<=now-issue<=TTL_SECONDS and issue-5<=start<=observed<=now+5 and now-observed<=MAX_RESPONSE_AGE and server_now>0):
        raise NativeDiagnosticError("expired or invalid market receipt clock")
    q=res[10].split("|");s=res[11].split("|")
    if len(q)!=10 or q[0]!="Q" or q[1] not in {"server_clock_fresh","stale","unavailable"} or len(s)!=5 or s[0]!="S":
        raise NativeDiagnosticError("invalid market fields")
    tick=int(q[2]);bid,ask,point,grid=_finite(*q[3:7]);digits,stops,freeze=map(int,q[7:])
    if min(point,grid,digits,stops,freeze)<0 or digits>20:
        raise NativeDiagnosticError("invalid contract values")
    has_quote=q[1]!="unavailable"
    age=server_now-tick//1000 if has_quote else None
    if has_quote and (tick<=0 or not 0<bid<=ask):raise NativeDiagnosticError("invalid bid/ask")
    if not has_quote and (tick or bid or ask):raise NativeDiagnosticError("unexpected quote values")
    if has_quote and (q[1]=="server_clock_fresh")!=(-2<=age<=5):raise NativeDiagnosticError("inconsistent quote freshness")
    period,wanted=PERIODS[tf];reported,n,current=map(int,s[2:])
    if reported!=wanted or not 0<=n<=wanted or len(res)!=13+n or s[1] not in {"requested_count_observed","partial","unavailable","invalid"}:
        raise NativeDiagnosticError("invalid market row count")
    if (s[1]=="requested_count_observed")!=(n==wanted) or (s[1]=="partial")!=(0<n<wanted):
        raise NativeDiagnosticError("market series status mismatch")
    if n and not 0<current<=server_now+2:raise NativeDiagnosticError("invalid forming-bar time")
    if not n and current:raise NativeDiagnosticError("invalid unavailable series")
    bars=[];last=None;gaps=0
    for line in res[12:-1]:
        b=line.split("|")
        if len(b)!=9 or b[0]!="B":raise NativeDiagnosticError("invalid bar row")
        t=int(b[1]);o,h,l,c=_finite(*b[2:6]);tv,spread,rv=map(int,b[6:])
        if not 0<t<current or not 0<l<=min(o,c)<=max(o,c)<=h or min(tv,spread,rv)<0 or (last is not None and t<=last):
            raise NativeDiagnosticError("invalid closed candle")
        if last is not None and t-last!=period:gaps+=1
        bars.append(dict(server_open_raw=t,open=o,high=h,low=l,close=c,tick_volume=tv,spread_points=spread,real_volume=rv))
        last=t
    offset=server_now-observed
    meta={"status":"native_market_snapshot_observed" if n==wanted and q[1]=="server_clock_fresh" else "native_market_snapshot_partial",
          "symbol":symbol,"timeframe":tf,"requested_bars":wanted,"closed_bars":n,"series_status":s[1],
          "first_server_open_raw":bars[0]["server_open_raw"] if n else None,"last_server_open_raw":last,
          "forming_server_open_raw":current or None,"nonuniform_bar_intervals":gaps,
          "local_observed_utc":datetime.fromtimestamp(observed,timezone.utc).isoformat(),
          "server_clock_raw":server_now,"terminal_clock_offset_estimate_seconds":offset,
          "quote_status":q[1],"server_quote_age_seconds":age,"bid":bid if has_quote else None,"ask":ask if has_quote else None,
          "quote_server_time_msc_raw":tick if has_quote else None,"point":point or None,"tick_size":grid or None,
          "digits":digits,"stops_level_points":stops,"freeze_level_points":freeze,
          "server_time_mapping_verified":False,"quote_freshness_utc_verified":False,"existing_strategy_data_eligible":False,
          "source_type":"local_native_unattested","receipt_sha256":digest,"order_authority":False,"order_submitted":False,
          "execution_authorized":False}
    return meta,bars

def verify(common,nonce,*,now=None,state_dir=None):
    common=_safe_path(common,directory=True);req,reply,used=_names(common,nonce)
    if used.exists():raise NativeDiagnosticError("market challenge consumed")
    request,_=_read(req);res,digest=_read(reply)
    meta,bars=_parse_market(common,nonce,request,res,digest,now=now)
    symbol=meta["symbol"];tf=meta["timeframe"]
    if state_dir is not None:
        folder=_safe_path(state_dir);folder.mkdir(parents=True,exist_ok=True)
        # The permitted symbol alphabet includes colon, unsupported in Windows paths.
        path=_safe_path(folder/("mt5-"+hashlib.sha256(symbol.encode()).hexdigest()[:12]+"-"+tf+"-"+nonce+".json"))
        snapshot=dict(meta,bars=bars)
        if path.exists():
            if not path.is_file() or path.stat().st_size>1024*1024 or json.loads(path.read_text(encoding="utf-8"))!=snapshot:
                raise NativeDiagnosticError("different market snapshot already exists")
        else:
            with path.open("x",encoding="utf-8") as f:json.dump(snapshot,f,indent=2,allow_nan=False)
        meta["snapshot_path"]=str(path)
    with used.open("x",encoding="ascii") as f:json.dump({"challenge":nonce,"receipt_sha256":digest,"order_authority":False},f)
    return meta

def _scan_market_archive(common,*,now=None,chart_key=None):
    """One bounded hash/scope validation path for summaries and selected charts."""
    import re
    common=_safe_path(common,directory=True)
    scope=service._scope(common);_,server,login=scope
    now=int(time.time() if now is None else now)
    latest={};invalid=0;other=0;valid=0;paths=[]
    chosen=None;ambiguous=False
    for path in common.glob("ICTSMC_native_market_*.consumed"):
        match=re.fullmatch(r"ICTSMC_native_market_([a-f0-9]{32})\.consumed",path.name)
        if match:paths.append(match[1])
        if len(paths)>256:raise NativeDiagnosticError("market archive review bound exceeded")
    for nonce in sorted(paths):
        try:
            req,reply,used=_names(common,nonce);r,_=_read(req)
            if len(r)!=7:raise NativeDiagnosticError("invalid archived market request")
            if r[2:4]!=[server,login]:other+=1;continue
            rows,digest=_read(reply);marker_lines,_=_read(used)
            marker=json.loads("\n".join(marker_lines))
            if (marker!={"challenge":nonce,"receipt_sha256":digest,"order_authority":False}
                or marker.get("order_authority") is not False or len(rows)<13):
                raise NativeDiagnosticError("market archive hash mismatch")
            issued=int(r[-1]);observed=int(rows[7])
            if not 0<issued<=now+5 or not issued-5<=observed<=min(now+5,issued+TTL_SECONDS):raise NativeDiagnosticError("market archive time mismatch")
            meta,bars=_parse_market(common,nonce,r,rows,digest,now=max(issued,observed))
            valid+=1
            key=(meta["symbol"],meta["timeframe"])
            selected={k:meta[k] for k in ("symbol","timeframe","requested_bars","closed_bars","series_status","nonuniform_bar_intervals","local_observed_utc","quote_status","server_time_mapping_verified")}
            if key not in latest or latest[key]["local_observed_utc"]<selected["local_observed_utc"]:latest[key]=selected
            if key==chart_key:
                if chosen is None or observed>chosen[0]:
                    chosen=(observed,meta,bars);ambiguous=False
                elif observed==chosen[0] and digest!=chosen[1]["receipt_sha256"]:
                    ambiguous=True
        except (OSError,UnicodeError,TypeError,ValueError,IndexError,OverflowError):invalid+=1
    if service._scope(common)!=scope:raise NativeDiagnosticError("market archive scope changed during review")
    summary={"status":"local_market_archive_observed" if valid and not invalid else "market_archive_missing_or_incomplete",
            "validated_receipts":valid,"invalid_receipts":invalid,"other_scope_ignored":other,
            "series":list(latest[key] for key in sorted(latest)),"archive_completeness_verified":False,
            "current_quote_verified":False,"time_mapping_verified":False,"execution_authorized":False}
    return summary,chosen,ambiguous

def review_market_archive(common,*,now=None):
    """Review consumed receipts; summary never returns raw bars or account identity."""
    return _scan_market_archive(common,now=now)[0]

def archived_chart(common,*,symbol,tf,now=None):
    """Return only the exact selected native series, with raw server-time labels.

    The archive is local and unattested; historical receipt freshness cannot
    establish current quotes, strategy eligibility, or an exchange-volume feed.
    """
    now=int(time.time() if now is None else now)
    summary,chosen,ambiguous=_scan_market_archive(common,now=now,chart_key=(symbol,tf))
    if summary["invalid_receipts"] or ambiguous:raise NativeDiagnosticError("market archive invalid or ambiguous")
    if chosen is None:raise LookupError("selected market series unavailable")
    observed,meta,bars=chosen
    if not bars:raise LookupError("selected market series has no closed bars")
    if observed>now:raise NativeDiagnosticError("market archive observation in future")
    return {"symbol":symbol,"timeframe":tf,"source":"Local MT5 demo archive (unattested)",
            "source_type":"local_native_unattested","venue":"MT5 demo broker (configured local scope)",
            "digest":meta["receipt_sha256"],"total_rows":len(bars),"requested_bars":meta["requested_bars"],
            "series_status":meta["series_status"],"nonuniform_bar_intervals":meta["nonuniform_bar_intervals"],
            "observed_at_utc":meta["local_observed_utc"],"observation_age_seconds":now-observed,
            "quote_status_at_observation":meta["quote_status"],"current_quote_verified":False,
            "server_time_mapping_verified":False,"strategy_data_eligible":False,
            "time_basis":"BROKER_SERVER_RAW_UNVERIFIED","volume_type":"MT5_TICK_VOLUME",
            "live":False,"execution_authorized":False,"premium_discount":{"status":"unavailable"},
            "bars":[{"timestamp":str(b["server_open_raw"]),"open":b["open"],"high":b["high"],
                     "low":b["low"],"close":b["close"],"volume":b["tick_volume"]} for b in bars[-192:]]}

def _prior(common,token,now):
    queue=_safe_path(common/QUEUE)
    if not queue.exists():return
    rows,_=_read(queue)
    if len(rows)!=3 or rows[:2]!=[VERSION,token]:raise NativeDiagnosticError("invalid prior market queue")
    req,reply,used=_names(common,rows[2])
    if used.exists():return
    r,_=_read(req)
    if len(r)!=7 or r[:2]!=[VERSION,rows[2]]:raise NativeDiagnosticError("invalid prior market request")
    if now-int(r[-1])>TTL_SECONDS:return
    raise NativeDiagnosticError("prior market request pending or unconsumed; native-market-verify --challenge "+rows[2])

def run(common,*,symbol,tf,state_dir=None,wait_seconds=MAX_WAIT,clock=time.time,sleeper=time.sleep):
    common=_safe_path(common,directory=True);token,server,login=service._scope(common);_validate_scope(server,login,symbol)
    if tf not in PERIODS or type(wait_seconds) is not int or not 1<=wait_seconds<=MAX_WAIT:
        raise NativeDiagnosticError("invalid market request")
    if status(common,now=clock())["status"]!="market_service_ready":
        return {"status":"market_service_not_ready","order_authority":False}
    lock=_safe_path(common/"ICTSMC_adaptive_service.client_lock");nonce=secrets.token_hex(16)
    try:handle=lock.open("x",encoding="ascii")
    except FileExistsError as exc:raise NativeDiagnosticError("another or interrupted native request") from exc
    try:
        with handle as f:f.write(nonce)
        service._prior_request_resolved(common,token,clock());_prior(common,token,clock())
        req,reply,_=_names(common,nonce)
        with req.open("x",encoding="ascii",newline="\r\n") as f:f.write("\n".join((VERSION,nonce,server,login,symbol,tf,str(int(clock()))))+"\n")
        tmp=_safe_path(common/("ICTSMC_market_queue_"+nonce+".tmp"))
        with tmp.open("x",encoding="ascii",newline="\r\n") as f:f.write("\n".join((VERSION,token,nonce))+"\n")
        try:
            for attempt in range(10):
                try:os.replace(tmp,_safe_path(common/QUEUE));break
                except PermissionError:
                    if attempt==9:raise
                    sleeper(.05)
        finally:
            if tmp.exists():tmp.unlink()
        deadline=time.monotonic()+wait_seconds
        while time.monotonic()<deadline:
            if reply.exists():return verify(common,nonce,now=clock(),state_dir=state_dir)
            sleeper(.25)
        return {"status":"market_snapshot_timeout","challenge":nonce,"order_authority":False}
    finally:
        lock.unlink(missing_ok=True)
