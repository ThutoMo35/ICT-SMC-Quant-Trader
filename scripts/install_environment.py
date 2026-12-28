"""Isolated installer; run with Python 3.11.5+ from the downloaded source."""
import argparse
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import venv

ROOT = Path(__file__).resolve().parents[1]
ENV = ROOT / ".ict-smc-env"
MARKER = ENV / ".ict-smc-owned"
STATE = ENV / "installation.json"

def configure_location(parent):
    """Select a dedicated child directory, never the selected parent itself."""
    global ENV, MARKER, STATE
    parent = Path(parent).expanduser().resolve(strict=True)
    if not parent.is_dir():
        raise ValueError("Installation location must be an existing directory")
    ENV = parent / ".ict-smc-env"
    if ENV.resolve() != ENV:
        raise ValueError("Redirected environment paths are not supported")
    MARKER = ENV / ".ict-smc-owned"
    STATE = ENV / "installation.json"

def run(*args):
    subprocess.run([str(a) for a in args], check=True)

def python_at():
    return ENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")

def install():
    if sys.version_info < (3, 11, 5) or sys.maxsize <= 2**32:
        raise SystemExit("64-bit Python 3.11.5 or newer is required by security-patched dependencies")
    if ENV.is_symlink() or (ENV.exists() and not MARKER.is_file()):
        raise SystemExit("Refusing to modify an unowned environment")
    if not ENV.exists():
        ENV.mkdir()
        MARKER.write_text("ict-smc-owned-v1", encoding="utf-8")
    STATE.unlink(missing_ok=True)
    venv.EnvBuilder(with_pip=True, system_site_packages=False).create(ENV)
    py = python_at()
    extras = ["financial-agents", "nlp", "test", "broker", "documents", "parquet", "orchestration", "market-research"]
    if sys.platform == "win32" and platform.machine().lower() in ("amd64", "x86_64"):
        extras.append("mt5")
    base = str(ROOT) + "[" + ",".join(extras) + "]"
    run(py, "-m", "pip", "install", "--upgrade", "pip", "setuptools>=84.1.0", "soupsieve>=4.0.0")
    run(py, "-m", "pip", "install", "--only-binary=:all:", base)
    run(py, "-m", "pip", "check")
    ml = str(ROOT) + "[" + ",".join(extras + ["ml"]) + "]"
    status = "unavailable"
    # Resolve the full combined environment before modifying it.
    probe = subprocess.run([str(py), "-m", "pip", "install", "--dry-run",
                            "--only-binary=:all:", ml])
    if probe.returncode == 0:
        run(py, "-m", "pip", "install", "--only-binary=:all:", ml)
        run(py, "-m", "pip", "check")
        check = subprocess.run([str(py), "-c",
            "import numpy as n; import xgboost as x; m=x.XGBRegressor(n_estimators=2,n_jobs=1,device='cpu'); a=n.array([[0.],[1.],[2.],[3.]]); m.fit(a,n.array([0.,1.,2.,3.])); assert n.isfinite(m.predict(a)).all()"])
        status = "cpu_smoke_passed" if check.returncode == 0 else "import_or_fit_failed"
    run(py, "-m", "pip", "check")
    run(py, "-c", "import ict_smc_quant")
    run(py, "-m", "pytest", "-q", ROOT / "tests")
    run(py, "-m", "pip", "install", "pip-audit")
    run(py, "-m", "pip", "check")
    run(py, "-m", "pip_audit")
    lock = subprocess.check_output([str(py), "-m", "pip", "freeze"], text=True)
    (ENV / "resolved-requirements.txt").write_text(lock, encoding="utf-8")
    STATE.write_text(json.dumps({"python":sys.version,"platform":platform.platform(),
        "machine":platform.machine(),"xgboost":status,"extras":extras,
        "regression":"passed", "dependency_audit":"passed", "optional_media":"not_installed_by_default"}, indent=2), encoding="utf-8")
    print("Installation validated:", STATE)

def uninstall():
    if ENV.is_symlink() or not MARKER.is_file():
        raise SystemExit("No owned environment found")
    shutil.rmtree(ENV)
    print("Application environment removed. Source and user data preserved.")

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["install","uninstall","launch"])
    parser.add_argument("--install-dir", type=Path, default=ROOT, help="Existing parent directory for the isolated environment")
    args = parser.parse_args()
    configure_location(args.install_dir)
    if args.action == "install":
        install()
    elif args.action == "uninstall":
        uninstall()
    else:
        if not MARKER.is_file() or not STATE.is_file():
            raise SystemExit("Run installation and validation first")
        run(python_at(), "-c", "from ict_smc_quant.broker_manager import serve; serve()")

if __name__ == "__main__":
    main()
