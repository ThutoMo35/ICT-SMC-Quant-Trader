"""Bounded read-only Windows terminal inventory; never initializes a broker.

Process names and local product version metadata are discovery hints, not
signed-publisher or account verification. No command lines, passwords, account
files, terminal launch, credential resolution or network access.
"""
from __future__ import annotations

from datetime import datetime, timezone
from math import isfinite
import json
import ntpath
import os
import re
import subprocess
import time

_MAX_ROWS = 128
_NAMES = {"terminal.exe", "terminal64.exe"}
_QUERY = r"""
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$incomplete = $false
function LocalPath([string]$p) { return ($p -match '^[A-Za-z]:\\' -and $p.Length -le 1024) }
function Row($p, $pidValue, $n) {
    $v = $null
    if (LocalPath $p) {
        try { $v = (Get-Item -LiteralPath $p -ErrorAction Stop).VersionInfo } catch {}
    } else { $p = $null }
    [pscustomobject]@{path=$p;pid=$pidValue;name=$n;product=$v.ProductName;
        description=$v.FileDescription;publisher=$v.CompanyName}
}
$procs = @(Get-CimInstance Win32_Process -Filter "Name='terminal.exe' OR Name='terminal64.exe'" | Select-Object -First 129)
if ($procs.Count -gt 128) { $incomplete = $true }
$rows = @(foreach ($p in ($procs | Select-Object -First 128)) {
    Row $p.ExecutablePath ([int]$p.ProcessId) $p.Name
})
$dirs = @()
foreach ($base in @($env:ProgramFiles,${env:ProgramFiles(x86)},$env:LOCALAPPDATA)) {
    if (LocalPath $base) { $dirs += (Join-Path $base 'MetaTrader 4'); $dirs += (Join-Path $base 'MetaTrader 5') }
}
if (LocalPath $env:APPDATA) {
    $root = Join-Path $env:APPDATA 'MetaQuotes\Terminal'
    if (Test-Path -LiteralPath $root -PathType Container) {
        $origins = @(Get-ChildItem -LiteralPath $root -Directory -ErrorAction Stop | Select-Object -First 129)
        if ($origins.Count -gt 128) { $incomplete = $true }
        foreach ($d in ($origins | Select-Object -First 128)) {
            $origin = Join-Path $d.FullName 'origin.txt'
            if (Test-Path -LiteralPath $origin -PathType Leaf) {
                try {
                    if ((Get-Item -LiteralPath $origin).Length -le 4096) {
                        $value = (Get-Content -LiteralPath $origin -Raw).Trim()
                        if (LocalPath $value) { $dirs += $value }
                    } else { $incomplete = $true }
                } catch { $incomplete = $true }
            }
        }
    }
}
foreach ($dir in ($dirs | Select-Object -Unique)) {
    foreach ($name in @('terminal.exe','terminal64.exe')) {
        if ($rows.Count -ge 128) { $incomplete = $true; break }
        $p = Join-Path $dir $name
        if ((Test-Path -LiteralPath $p -PathType Leaf) -and -not ($rows.path -contains $p)) {
            $rows += Row $p $null $name
        }
    }
}
@{rows=@($rows);incomplete=$incomplete} | ConvertTo-Json -Depth 4 -Compress
"""


def _text(value, limit=160):
    if value is None:
        return None
    if not isinstance(value, str) or len(value)>limit or any(ord(c)<32 for c in value):
        raise ValueError("invalid inventory metadata")
    return value.strip() or None


def _path(value):
    value = _text(value, 1024)
    if value is None:
        return None
    if not re.match(r"^[A-Za-z]:\\", value) or ntpath.basename(value).casefold() not in _NAMES:
        raise ValueError("unexpected terminal path")
    return ntpath.normpath(value)


def _platform(product, description):
    matches = set(re.findall(r"\bmetatrader\s*([45])\b", " ".join(x or "" for x in (product,description)),re.I))
    return "MT"+next(iter(matches)) if len(matches)==1 else "unknown"


def _parse(payload):
    if not isinstance(payload, dict) or set(payload)!={"rows","incomplete"} or type(payload["incomplete"]) is not bool:
        raise ValueError("invalid inventory response")
    rows=payload["rows"]
    if not isinstance(rows,list) or len(rows)>_MAX_ROWS:
        raise ValueError("invalid inventory size")
    out=[]
    pids=set()
    running_paths=set()
    installed={}
    for raw in rows:
        if not isinstance(raw,dict) or set(raw)!={"path","pid","name","product","description","publisher"}:
            raise ValueError("invalid inventory row")
        name=_text(raw["name"])
        path=_path(raw["path"])
        if not name or name.casefold() not in _NAMES or (path and ntpath.basename(path).casefold()!=name.casefold()):
            raise ValueError("unexpected executable name")
        pid=raw["pid"]
        if pid is not None and (type(pid) is not int or not 0<pid<2**32 or pid in pids):
            raise ValueError("invalid or duplicate process identity")
        if pid is None and path is None:
            raise ValueError("installed candidate requires executable path")
        product,description,publisher=(_text(raw[k]) for k in ("product","description","publisher"))
        platform=_platform(product,description)
        record=dict(platform=platform, state="running" if pid is not None else
                    "installed_running_unknown" if payload["incomplete"] else "installed_not_running",
                    pid=pid,executable_path=path,executable_name=name,
                    platform_evidence="file_version_metadata" if platform!="unknown" else "unverified",
                    publisher_label=publisher,broker_name=None,account_mode="unknown",
                    execution_authorized=False)
        if pid is not None:
            pids.add(pid)
            if path: running_paths.add(path.casefold())
            out.append(record)
        else:
            installed[path.casefold()]=record
    out.extend(r for k,r in installed.items() if k not in running_paths)
    return sorted(out,key=lambda r:(r["platform"],r["state"],r["pid"] or 0,r["executable_path"] or ""))


def discover_terminals(*, windows=None, runner=None):
    """No automatic terminal connection. An empty successful scan differs from failure."""
    windows = os.name=="nt" if windows is None else windows
    runner = subprocess.run if runner is None else runner
    result=dict(status="unsupported_host",terminals=[],execution_authorized=False,
                observed_at=datetime.now(timezone.utc).isoformat(),
                scope="running_known_executable_names_and_local_install_hints")
    if not windows:
        return result
    try:
        system_root=os.environ.get("SystemRoot", r"C:\Windows")
        ps=ntpath.join(system_root,"System32","WindowsPowerShell","v1.0","powershell.exe")
        completed=runner([ps,"-NoLogo","-NoProfile","-NonInteractive","-Command",_QUERY],
                         shell=False,capture_output=True,text=True,encoding="utf-8",
                         errors="strict",timeout=8,check=True)
        if len(completed.stdout)>512_000:
            raise ValueError("inventory exceeds size bound")
        payload=json.loads(completed.stdout)
        result.update(status="partial" if payload["incomplete"] else "observed",
                      terminals=_parse(payload))
    except (OSError,subprocess.SubprocessError,ValueError,TypeError,KeyError,UnicodeError):
        result.update(status="unavailable",terminals=[])
    return result


def project_broker_observations(snapshots, *, now=None):
    """Fresh cached paired demo metadata, never guessed from a process or path."""
    now=time.time() if now is None else now
    out=[]
    for platform in ("MT4","MT5"):
        s=snapshots.get(platform)
        if not s or s.get("terminal")!=platform or s.get("is_demo") is not True:
            continue
        received=s.get("received_epoch")
        interval=s.get("heartbeat_interval_ms",5000)
        if (type(received) not in (float,int) or type(interval) not in (float,int)
                or not isfinite(received) or not isfinite(interval)
                or not 1000<=interval<=30000 or not 0<=now-received<=interval*4/1000):
            continue
        try:
            broker,server=(_text(s.get(k)) for k in ("broker_company","server"))
        except ValueError:
            continue
        if broker and server:
            out.append(dict(platform=platform,broker_name=broker,server_name=server,
                account_mode="demo",evidence="recent_paired_read_only_snapshot",
                heartbeat_age_seconds=round(now-received,3),
                instance_pid=None,execution_authorized=False))
    return out


def native_server_hint(*, common=None, now=None):
    """Fresh bound native service scope, explicitly local/unattested.

    No probe is sent and no account number, scope token or private file is
    returned. A server name is not the verified broker's legal identity.
    """
    if common is None and os.name != "nt":
        return None
    try:
        from .native_mt5_probe import common_directory
        from . import native_adaptive_service as service
        common=common if common is not None else common_directory()
        before=service._scope(common)
        status=service.status(common, now=now)
        if (status.get("status")!="service_ready" or status.get("demo_scope_ready") is not True
                or service._scope(common)!=before):
            return None
        return dict(platform="MT5",server_name=_text(before[1]),broker_name=None,
                    account_mode="demo_reported",evidence="local_native_heartbeat_unattested",
                    instance_pid=None,execution_authorized=False)
    except (OSError,ValueError,TypeError,AttributeError,UnicodeError):
        return None
