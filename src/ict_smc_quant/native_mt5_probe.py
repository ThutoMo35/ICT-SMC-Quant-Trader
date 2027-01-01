"""Challenge-bound local MQL5 file diagnostics; never execution authorization."""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import secrets
import stat
import time
from importlib.resources import files
from pathlib import Path

VERSION = "ICTSMC_NATIVE_V1"
NONCE = re.compile(r"[a-f0-9]{32}\Z")
LABEL = re.compile(r"[A-Za-z0-9._ /#:+-]{1,100}\Z")
SCRIPT = "ICTSMC_NativeProbe.mq5"
TTL_SECONDS = 900
MAX_RESPONSE_AGE = 120
MAX_SIZE = 4096


class NativeDiagnosticError(ValueError):
    """Controlled native validation message, safe for the local CLI.

    Raise only for our own diagnostic text (and validated challenge IDs).
    Never wrap arbitrary file contents, paths or third-party exception text.
    """


def _safe_path(p: Path, *, directory=False) -> Path:
    p = p.absolute()
    for ancestor in [p, *p.parents]:
        try:
            info = ancestor.lstat()
        except FileNotFoundError:
            continue
        if ancestor.is_symlink() or getattr(info, "st_file_attributes", 0) & 0x400:
            raise NativeDiagnosticError("redirected filesystem path rejected")
    if directory and not p.is_dir():
        raise NativeDiagnosticError("expected existing directory")
    return p


def _validate_scope(server, login, symbol):
    if not (isinstance(server, str) and LABEL.fullmatch(server) and server.strip()==server
            and server.casefold() not in {"demo", "live", "unknown"}):
        raise NativeDiagnosticError("exact broker server required")
    if not isinstance(login, str) or not re.fullmatch(r"[1-9][0-9]{0,18}", login):
        raise NativeDiagnosticError("positive numeric demo login required")
    if not isinstance(symbol, str) or not re.fullmatch(r"[A-Za-z0-9._#:+-]{1,80}", symbol):
        raise NativeDiagnosticError("exact chart symbol required")


def common_directory() -> Path:
    appdata = os.environ.get("APPDATA")
    if not appdata:
        raise NativeDiagnosticError("Select the MT5 common Files directory explicitly.")
    return Path(appdata) / "MetaQuotes" / "Terminal" / "Common" / "Files"


def _names(common: Path, nonce: str):
    if not isinstance(nonce,str) or not NONCE.fullmatch(nonce):
        raise NativeDiagnosticError("invalid challenge")
    base = "ICTSMC_native_" + nonce
    return tuple(_safe_path(common / (base + suffix)) for suffix in (".req", ".reply", ".consumed"))


def _read(path):
    path = _safe_path(path)
    info = path.stat()
    if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_SIZE:
        raise NativeDiagnosticError("invalid local file")
    with path.open("rb") as f:
        raw = f.read(MAX_SIZE+1)
    if len(raw)>MAX_SIZE:
        raise NativeDiagnosticError("oversized local response")
    return raw.decode("ascii", errors="strict").splitlines(), hashlib.sha256(raw).hexdigest()


def _prepare_check(common: Path, data_dir: Path, *, server: str, login: str,
                   symbol: str, side: str, version: str, script: str,
                   script_bytes, names, now=None):
    """Shared file preparation for the two check-only protocols.

    Callers retain their own version, script generator, name binding and
    verifier. This only stages a hypothetical request, never an order.
    """
    _validate_scope(server, login, symbol)
    if side not in {"buy", "sell"}:
        raise NativeDiagnosticError("choose buy or sell for the hypothetical check")
    common = _safe_path(common, directory=True)
    directory = _safe_path(data_dir / "MQL5" / "Scripts", directory=True)
    path = _safe_path(directory / script)
    raw = script_bytes()
    if path.exists():
        if not path.is_file() or path.stat().st_size != len(raw) or path.read_bytes() != raw:
            raise NativeDiagnosticError("existing different check script; refusing overwrite")
    else:
        with path.open("xb") as f:
            f.write(raw)
    nonce = secrets.token_hex(16)
    req, _, _ = names(common, nonce)
    with req.open("x", encoding="ascii", newline="\r\n") as f:
        f.write("\n".join((version, nonce, server, login, symbol, side,
                           str(int(time.time() if now is None else now)))) + "\n")
    return {"status": "native_check_prepared", "challenge": nonce, "script_path": str(path),
            "script_sha256": hashlib.sha256(raw).hexdigest(), "expires_in_seconds": TTL_SECONDS,
            "order_authority": False, "order_submitted": False}


def prepare(common: Path, data_dir: Path, *, server: str, login: str, symbol: str, now=None):
    _validate_scope(server,login,symbol)
    common = _safe_path(common, directory=True)
    scripts = _safe_path(data_dir / "MQL5" / "Scripts", directory=True)
    destination = _safe_path(scripts / SCRIPT)
    src = files("ict_smc_quant").joinpath("resources",SCRIPT).read_bytes()
    if destination.exists():
        if not destination.is_file() or destination.stat().st_size != len(src) or destination.read_bytes()!=src:
            raise NativeDiagnosticError("existing different native script; refusing overwrite")
    else:
        with destination.open("xb") as f:
            f.write(src)
    nonce=secrets.token_hex(16)
    req,_,_=_names(common,nonce)
    now=int(time.time() if now is None else now)
    with req.open("x", encoding="ascii", newline="\r\n") as f:
        f.write("\n".join((VERSION,nonce,server,login,symbol,str(now)))+"\n")
    return {"status":"prepared","challenge":nonce,"expires_in_seconds":TTL_SECONDS,
            "script_path":str(destination),"script_sha256":hashlib.sha256(src).hexdigest(),
            "order_authority":False}


def verify(common: Path, nonce: str, *, now=None):
    """Consume a challenge once. Never provides a broker eligibility receipt."""
    common = _safe_path(common,directory=True)
    req,reply,used=_names(common,nonce)
    if used.exists():
        raise NativeDiagnosticError("challenge already consumed")
    request,_=_read(req)
    response,response_hash=_read(reply)
    if len(request)!=6 or len(response)!=20:
        raise NativeDiagnosticError("malformed local observation")
    version,rnonce,server,login,symbol,issued=request
    _validate_scope(server,login,symbol)
    if version!=VERSION or rnonce!=nonce or response[:5]!=[VERSION,nonce,server,login,symbol] or response[-1]!="END":
        raise NativeDiagnosticError("scope mismatch or incomplete observation")
    now=int(time.time() if now is None else now)
    try:
        issue=int(issued); observed=int(response[5]); build=int(response[7])
        balance,equity,margin=map(float,response[9:12])
        leverage,positions,orders=map(int,response[12:15])
        bid,ask=map(float,response[16:18]); tick_msc=int(response[18])
    except (ValueError,OverflowError) as exc:
        raise NativeDiagnosticError("invalid numeric observation") from exc
    if not (0<=now-issue<=TTL_SECONDS and issue-5<=observed<=now+5 and now-observed<=MAX_RESPONSE_AGE):
        raise NativeDiagnosticError("expired, replayed or future observation")
    if response[6]!="demo" or build<=0 or not re.fullmatch(r"[A-Z0-9]{2,12}", response[8]):
        raise NativeDiagnosticError("invalid demo mode or terminal metadata")
    if not (all(math.isfinite(v) for v in (balance,equity,margin,bid,ask))
            and leverage>0 and positions>=0 and orders>=0 and response[15] in {"0","1"}):
        raise NativeDiagnosticError("invalid account values")
    tick_available=response[15]=="1"
    if tick_available and not (0<bid<=ask and tick_msc>0):
        raise NativeDiagnosticError("invalid quote")
    if not tick_available and (bid!=0 or ask!=0 or tick_msc!=0):
        raise NativeDiagnosticError("inconsistent missing quote")
    # Native MT5 tick clock may be broker-server time; never assert UTC quote freshness.
    marker={"challenge":nonce,"response_sha256":response_hash,
            "observed_local_utc_seconds":observed,"order_authority":False}
    with used.open("x",encoding="ascii") as f:
        json.dump(marker,f)
    return {"status":"native_demo_snapshot_observed","account_match":True,"demo":True,
            "terminal_build":build,"currency":response[8],"balance":balance,"equity":equity,
            "free_margin":margin,"leverage":leverage,"open_positions":positions,"pending_orders":orders,
            "symbol":symbol,"tick_available":tick_available,"bid":bid if tick_available else None,
            "ask":ask if tick_available else None,"quote_freshness_verified":False,
            "evidence_type":"local_file_unattested","order_authority":False,
            "receipt_sha256":marker["response_sha256"]}
