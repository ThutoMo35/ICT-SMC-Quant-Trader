"""Transactional release installer. CPU-first; never authorizes trading."""
import argparse
import json
import os
from pathlib import Path
import platform
import shutil
import signal
import tempfile
import sqlite3
from contextlib import closing
import subprocess
import sys
import time
import uuid
import webbrowser

SOURCE = Path(__file__).resolve().parents[1]
PREFS = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "ICT-SMC-Brain" / "setup.json"
GIB = 1024**3

def atomic_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + "." + uuid.uuid4().hex + ".tmp")
    try:
        with temp.open("x",encoding="utf-8") as f:
            json.dump(value,f,indent=2,allow_nan=False)
            f.flush()
            os.fsync(f.fileno())
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)

def preferences():
    try:
        value = json.loads(PREFS.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}

def hardware():
    info = {"cpu": platform.processor(), "architecture": platform.machine(),
            "logical_cpus": os.cpu_count(), "ram_bytes": None, "gpu": "unknown",
            "compute": "cpu", "python": platform.python_version()}
    if os.name == "nt":
        try:
            cmd = "Get-CimInstance Win32_ComputerSystem | Select-Object TotalPhysicalMemory | ConvertTo-Json -Compress"
            info["ram_bytes"] = json.loads(subprocess.check_output(["powershell", "-NoProfile", "-Command", cmd], timeout=15))["TotalPhysicalMemory"]
            info["gpu"] = subprocess.check_output(["powershell", "-NoProfile", "-Command", "(Get-CimInstance Win32_VideoController).Name"], text=True, timeout=15).strip()
        except (OSError, ValueError, KeyError, subprocess.SubprocessError):
            pass
    return info

def preflight(parent, data, models):
    for p in (parent, data, models):
        if not p.is_dir():
            raise ValueError(f"Select an existing folder: {p}")
    free = shutil.disk_usage(parent).free
    if free < 10 * GIB:
        raise ValueError("Installation requires at least 10 GiB free")
    for p in (data, models):
        if shutil.disk_usage(p).free < GIB:
            raise ValueError(f"Less than 1 GiB free: {p}")
    if sys.version_info < (3, 11, 5) or sys.maxsize <= 2**32:
        raise ValueError("64-bit Python 3.11.5 or newer required by security-patched dependencies; use a current patched interpreter")
    base=(parent/"ICT-SMC-Brain").resolve()
    for p in (data,models):
        if p.resolve().is_relative_to(base) and any(part.startswith("release-") for part in p.resolve().relative_to(base).parts):
            raise ValueError("Persistent folders must be outside versioned releases")
    for p in {parent,data,models}:
        try:
            with tempfile.NamedTemporaryFile(dir=p):pass
        except OSError as exc:
            raise ValueError(f"Folder is not writable: {p}") from exc
    if os.name=="nt":
        node=shutil.which("node");npm=shutil.which("npm.cmd")
        if not node or not npm:
            raise ValueError("Install Node.js and npm before starting ICT-SMC Command Center setup")
        version=subprocess.check_output([node,"--version"],text=True,timeout=10).strip().lstrip("v")
        if tuple(int(x) for x in version.split(".")[:2])<(18,18):
            raise ValueError("Node.js >=18.18 required by bundled Next.js; use a supported patched LTS")
    return hardware()

def persistent_paths(data):
    root=Path(data).resolve(strict=True)/"ICT-SMC-Brain-state"
    if root.is_symlink() or root.resolve()!=root:
        raise ValueError("Redirected persistent state directory")
    root.mkdir(exist_ok=True)
    return root,root/"telemetry.sqlite3",root/"diagnostics.sqlite3"

def launch_environment(state, release):
    """Version-independent local state; never restore active orders on restart."""
    root,telemetry,diagnostics=persistent_paths(state["data"])
    if any(p.is_symlink() for p in (telemetry,diagnostics)):
        raise ValueError("Redirected persistent database")
    # Keep the old default local DB untouched. A SQLite backup preserves WAL
    # records on first launch of the new layout, not filesystem copying.
    legacy=Path.home()/".ict_smc_quant"/"telemetry.sqlite3"
    if not telemetry.exists() and legacy.is_file() and not legacy.is_symlink():
        temporary=root/("telemetry-migration-"+uuid.uuid4().hex+".sqlite3")
        try:
            with closing(sqlite3.connect(legacy.as_uri()+"?mode=ro",uri=True)) as old, closing(sqlite3.connect(temporary)) as new:
                old.backup(new)
            os.replace(temporary,telemetry)
        finally:
            temporary.unlink(missing_ok=True)
    env=os.environ.copy()
    env.pop("ICT_SMC_SOURCE_DIR",None)
    env.update(ICT_SMC_DATA_DIR=state["data"],ICT_SMC_MODEL_DIR=state["models"],
               ICTSMC_TELEMETRY_DB=str(telemetry),
               ICTSMC_TASK_HISTORY_DB=str(diagnostics))
    return env

def progress(percent, message):
    print(f"PROGRESS {percent} {message}", flush=True)

class Cancelled(Exception):
    pass

def check_cancel(token):
    if token and token.exists():
        raise Cancelled("Installation cancelled")

def run(args, token, env, allow_failure=False):
    check_cancel(token)
    kwargs = {"env": env}
    if os.name == "nt":
        kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        kwargs["start_new_session"] = True
    p = subprocess.Popen([str(a) for a in args], **kwargs)
    try:
        while p.poll() is None:
            check_cancel(token)
            time.sleep(.2)
    except BaseException:
        if os.name == "nt":
            subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"], check=False)
        else:
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        p.wait()
        raise
    if p.returncode and not allow_failure:
        raise subprocess.CalledProcessError(p.returncode, args)
    return p.returncode

def install(parent, data, models, token=None, historical_data=False):
    info = preflight(parent, data, models)
    base = parent / "ICT-SMC-Brain"
    if base.resolve() != base:
        raise ValueError("Redirected installation root")
    base.mkdir(exist_ok=True)
    lock = base / ".install-lock"
    lock.mkdir()  # exclusive; stale lock requires manual inspection
    release = base / ("release-" + uuid.uuid4().hex)
    activated = False
    try:
        check_cancel(token)
        release.mkdir()
        progress(5, "Hardware and storage checked")
        src = release / "source"
        src.mkdir()
        for name in ("src", "tests", "scripts", "docs", "config", "data", "mt4", "frontend", "pyproject.toml", "README.md"):
            check_cancel(token)
            item = SOURCE / name
            if item.is_dir():
                shutil.copytree(item, src / name, ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache", "node_modules", ".next", ".env", ".env.*"))
            elif item.is_file():
                shutil.copy2(item, src / name)
        env = os.environ.copy()
        temp = release / "temp"
        temp.mkdir()
        env.pop("PIP_NO_CACHE_DIR", None)
        env.update(TEMP=str(temp), TMP=str(temp), TMPDIR=str(temp), PIP_CACHE_DIR=str(base / "pip-cache"), PIP_DEFAULT_TIMEOUT="120", PIP_RETRIES="8")
        venv = release / "env"
        run([sys.executable, "-m", "venv", venv], token, env)
        py = venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        progress(20, "Installing dependencies")
        run([py, "-m", "pip", "install", "--upgrade", "pip", "setuptools>=84.1.0", "soupsieve>=4.0.0"], token, env)
        extras = ["financial-agents", "nlp", "test", "broker", "documents", "parquet", "orchestration", "market-research"]
        if sys.platform == "win32" and platform.machine().lower() in ("amd64", "x86_64"):
            extras.append("mt5")
        package = lambda e: str(src) + "[" + ",".join(e) + "]"
        run([py, "-m", "pip", "install", "--only-binary=:all:", package(extras)], token, env)
        progress(55, "Checking optional CPU machine learning")
        ml = package(extras + ["ml"])
        status = "unavailable"
        if run([py, "-m", "pip", "install", "--dry-run", "--only-binary=:all:", ml], token, env, True) == 0:
            run([py, "-m", "pip", "install", "--only-binary=:all:", ml], token, env)
            status = "cpu_smoke_passed" if run([py, "-c", "import numpy as n; import xgboost as x; a=n.array([[0.],[1.],[2.],[3.]]); m=x.XGBRegressor(n_estimators=2,n_jobs=1,device='cpu'); m.fit(a,n.arange(4)); assert n.isfinite(m.predict(a)).all()"], token, env, True) == 0 else "import_or_fit_failed"
        progress(80, "Running regression tests")
        run([py, "-m", "pip", "check"], token, env)
        run([py, "-c", "import ict_smc_quant, ccxt, yfinance, selenium, bs4, agno, openai, mcp, pandas, requests"], token, env)
        run([py, "-m", "pytest", "-q", "-W", "error::pytest.PytestUnraisableExceptionWarning", src / "tests"], token, env)
        check_cancel(token)
        if os.name == "nt":
            progress(90, "Building ICT-SMC Command Center desktop interface")
            node = shutil.which("node")
            npm = shutil.which("npm.cmd")
            if not node or not npm:
                raise RuntimeError("Node.js and npm are required for ICT-SMC Command Center desktop installation")
            run([py, "-m", "pip", "install", "pywebview==5.4"], token, env)
            run([npm, "--prefix", src / "frontend", "ci", "--include=dev"], token, env)
            # Audit the complete actual frontend install, including build tooling.
            # Nonzero (advisory, offline, or audit failure) blocks activation.
            run([npm, "--prefix", src / "frontend", "audit", "--include=dev", "--audit-level=high"], token, env)
            run([npm, "--prefix", src / "frontend", "run", "build"], token, env)
            if not (src / "frontend" / ".next" / "BUILD_ID").is_file():
                raise RuntimeError("ICT-SMC Command Center build missing")
        progress(94, "Checking installed Python dependencies for vulnerabilities")
        run([py, "-m", "pip", "install", "pip-audit"], token, env)
        run([py, "-m", "pip", "check"], token, env)
        run([py, "-m", "pip_audit"], token, env)
        if historical_data:
            progress(95, "Collecting optional MT5 historical data")
            result = run([py, src / "scripts" / "collect_mt5_history.py", "--output", data / "historical" / "mt5", "--count", "10000"], token, env, True)
            history_status = "completed" if result == 0 else "partial_or_unavailable"
        else:
            history_status = "skipped"
        check_cancel(token)
        state = {"frontend_dependency_audit": "passed_high_threshold" if os.name == "nt" else "not_applicable", "dependency_audit": "passed", "optional_media": "not_installed_by_default", "historical_data": history_status, "release": release.name, "data": str(data), "models": str(models), "hardware": info, "xgboost": status}
        atomic_json(release / "validated.json", state)
        atomic_json(base / "active.json", state)
        activated = True
        try:
            atomic_json(PREFS, {"parent": str(parent), "data": str(data), "models": str(models)})
        except OSError:
            print("WARNING Setup preference save failed; validated active release is intact",flush=True)
        progress(100, "Validated installation activated")
    finally:
        if not activated and release.exists():
            shutil.rmtree(release)
        lock.rmdir()

def release_file(path, label):
    """Reject missing or redirected files in the local release layout."""
    if not path.is_file() or path.is_symlink() or path.resolve() != path:
        raise ValueError(f"{label} missing or redirected; repair before launch")
    return path


def launch(parent):
    base = parent / "ICT-SMC-Brain"
    if not base.is_dir() or base.is_symlink() or base.resolve() != base:
        raise ValueError("Installation root missing or redirected")
    state = json.loads(release_file(base / "active.json", "Active release manifest").read_text())
    if not isinstance(state, dict):
        raise ValueError("Invalid active release manifest")
    name = state.get("release")
    if not isinstance(name, str) or not name.startswith("release-") or Path(name).name != name:
        raise ValueError("Invalid release")
    release = base / name
    if not release.is_dir() or release.is_symlink() or release.resolve() != release:
        raise ValueError("Release not validated")
    receipt = release_file(release / "validated.json", "Validated release manifest")
    if json.loads(receipt.read_text()) != state:
        raise ValueError("Active release manifest differs from validated manifest")
    if state.get("dependency_audit") != "passed":
        raise ValueError("Validated dependency audit required; repair before launch")
    # POSIX venv interpreters are legitimately symlinks to the system Python.
    # The Windows installation uses a copied interpreter inside the release.
    py = release / "env" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if os.name == "nt":
        # Do not degrade an incomplete audited Windows release into the
        # detached diagnostic server. Validate before touching persistent state.
        if state.get("frontend_dependency_audit") != "passed_high_threshold":
            raise ValueError("Validated ICT-SMC Command Center dependency audit required; repair before launch")
        release_file(py, "Installed Python environment")
        host = release_file(release / "source" / "scripts" / "desktop_host.py", "ICT-SMC Command Center desktop host")
        frontend = release / "source" / "frontend"
        build = release_file(frontend / ".next" / "BUILD_ID", "Validated ICT-SMC Command Center build")
        if not build.read_text(encoding="utf-8").strip():
            raise ValueError("Validated ICT-SMC Command Center build ID empty; repair before launch")
        release_file(frontend / "node_modules" / "next" / "dist" / "bin" / "next", "Installed ICT-SMC Command Center launcher")
    elif not py.is_file():
        raise ValueError("Installed Python environment missing; repair before launch")
    env = launch_environment(state, release)
    if os.name == "nt":
        progress(90, "Starting supervised ICT-SMC Command Center desktop application")
        subprocess.run([str(py), str(host)], env=env, check=True)
        progress(100, "Desktop application closed")
        return
    # A unique readiness marker proves this child bound the loopback port.
    ready = base / ("launch-" + uuid.uuid4().hex + ".ready")
    code = ("from pathlib import Path; import sys; "
            "from ict_smc_quant.broker_manager import ThreadingHTTPServer, make_handler, BrokerManagerState; "
            "server=ThreadingHTTPServer(('127.0.0.1',8765),make_handler(BrokerManagerState())); "
            "Path(sys.argv[1]).touch(); server.serve_forever()")
    log = base / "broker-manager.log"
    flags = subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS if os.name == "nt" else 0
    with log.open("ab") as output:
        child = subprocess.Popen([str(py), "-u", "-c", code, str(ready)],
                                 env=env, cwd=release / "source", stdin=subprocess.DEVNULL,
                                 stdout=output, stderr=output, creationflags=flags,
                                 start_new_session=os.name != "nt")
    try:
        deadline = time.monotonic() + 30
        while not ready.exists():
            if child.poll() is not None or time.monotonic() >= deadline:
                if child.poll() is None:
                    child.terminate()
                    child.wait(timeout=5)
                raise RuntimeError(f"Broker manager startup failed; see {log}")
            time.sleep(.1)
        if child.poll() is not None:
            raise RuntimeError(f"Broker manager exited; see {log}")
        if not webbrowser.open("http://127.0.0.1:8765/"):
            print("Open http://127.0.0.1:8765/ in your browser", flush=True)
        progress(100, "Broker manager started at http://127.0.0.1:8765/")
    finally:
        ready.unlink(missing_ok=True)

def main():
    p = argparse.ArgumentParser()
    p.add_argument("action", choices=["install", "launch"])
    p.add_argument("--parent", type=Path, required=True)
    p.add_argument("--data", type=Path)
    p.add_argument("--models", type=Path)
    p.add_argument("--cancel-token", type=Path)
    p.add_argument("--historical-data", action="store_true", help="Optionally collect MT5 major FX and gold history; requires connected terminal")
    a = p.parse_args()
    parent = a.parent.resolve(strict=True)
    if a.action == "launch":
        launch(parent)
    else:
        try:
            install(parent, (a.data or parent).resolve(strict=True), (a.models or parent).resolve(strict=True), a.cancel_token, historical_data=a.historical_data)
        except Cancelled:
            print("Cancelled; previous active release preserved", flush=True)
            sys.exit(2)

if __name__ == "__main__":
    main()
