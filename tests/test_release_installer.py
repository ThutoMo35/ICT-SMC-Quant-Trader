import importlib.util
from pathlib import Path
import pytest

def load():
    p = Path(__file__).resolve().parents[1] / "scripts" / "release_installer.py"
    spec = importlib.util.spec_from_file_location("release_installer_test", p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m

def test_cancel_preserves_active(tmp_path, monkeypatch):
    m = load()
    monkeypatch.setattr(m, "preflight", lambda *a: {})
    base = tmp_path / "ICT-SMC-Brain"
    base.mkdir()
    active = base / "active.json"
    active.write_text("previous")
    token = tmp_path / "cancel"
    token.touch()
    with pytest.raises(m.Cancelled):
        m.install(tmp_path, tmp_path, tmp_path, token)
    assert active.read_text() == "previous"
    assert list(base.iterdir()) == [active]

def test_atomic_json(tmp_path):
    m = load()
    p = tmp_path / "state.json"
    m.atomic_json(p, {"a": 1})
    assert m.json.loads(p.read_text()) == {"a": 1}

def test_preflight_low_space(tmp_path, monkeypatch):
    m = load()
    monkeypatch.setattr(m.shutil, "disk_usage", lambda p: type("Usage", (), {"free": 0})())
    with pytest.raises(ValueError, match="10 GiB"):
        m.preflight(tmp_path, tmp_path, tmp_path)


def test_preflight_rejects_incompatible_patch_version(tmp_path, monkeypatch):
    m = load()
    monkeypatch.setattr(m.shutil, 'disk_usage', lambda p: type('Usage', (), {'free': 20 * m.GIB})())
    monkeypatch.setattr(m.sys, 'version_info', (3, 11, 3))
    with pytest.raises(ValueError, match=r'3\.11\.5'):
        m.preflight(tmp_path, tmp_path, tmp_path)


def test_failed_security_audit_preserves_previous_release(tmp_path, monkeypatch):
    m = load()
    monkeypatch.setattr(m, 'preflight', lambda *a: {})
    monkeypatch.setattr(m, 'SOURCE', tmp_path / 'empty-source')
    monkeypatch.setattr(m.shutil, 'which', lambda name: name)
    base = tmp_path / 'ICT-SMC-Brain'
    base.mkdir()
    active = base / 'active.json'
    active.write_text('previous')
    invocations = []
    def fake_run(args, token, env, allow_failure=False):
        invocations.append([str(a) for a in args])
        if 'build' in args and '--prefix' in args:
            d = Path(args[args.index('--prefix') + 1]) / '.next'
            d.mkdir(parents=True)
            (d / 'BUILD_ID').touch()
        if 'pip_audit' in args:
            raise m.subprocess.CalledProcessError(1, args)
        return 0
    monkeypatch.setattr(m, 'run', fake_run)
    with pytest.raises(m.subprocess.CalledProcessError):
        m.install(tmp_path, tmp_path, tmp_path)
    assert active.read_text() == 'previous'
    assert list(base.iterdir()) == [active]
    assert any('pip_audit' in args for args in invocations)
    assert not any('[media]' in a or ',media,' in a for args in invocations for a in args)


def test_persistent_storage_is_release_independent_and_legacy_copy_preserved(tmp_path,monkeypatch):
    import sqlite3
    m=load()
    home=tmp_path/"home";home.mkdir();data=tmp_path/"data";data.mkdir();models=tmp_path/"models";models.mkdir()
    legacy=home/".ict_smc_quant"/"telemetry.sqlite3";legacy.parent.mkdir()
    with sqlite3.connect(legacy) as db:
        db.execute("CREATE TABLE sample(value TEXT)")
        db.execute("INSERT INTO sample VALUES('preserve')")
    monkeypatch.setattr(m.Path,"home",lambda:home)
    state={"data":str(data),"models":str(models)}
    paths=[]
    for name in ("release-one","release-two"):
        env=m.launch_environment(state,tmp_path/name)
        paths.append(env["ICTSMC_TELEMETRY_DB"])
        with sqlite3.connect(paths[-1]) as db:assert db.execute("SELECT value FROM sample").fetchone()==("preserve",)
        assert env["ICTSMC_TASK_HISTORY_DB"].endswith("diagnostics.sqlite3")
        assert str(data) in env["ICTSMC_TELEMETRY_DB"]
    assert paths[0]==paths[1] and legacy.is_file()

def test_preflight_rejects_persistent_path_inside_versioned_release(tmp_path,monkeypatch):
    m=load()
    path=tmp_path/"ICT-SMC-Brain"/"release-old"
    path.mkdir(parents=True)
    monkeypatch.setattr(m.shutil,"disk_usage",lambda p:type("Usage",(),{"free":20*m.GIB})())
    with pytest.raises(ValueError,match="outside versioned releases"):
        m.preflight(tmp_path,path,tmp_path)


def test_windows_frontend_audit_failure_prevents_build_and_activation(tmp_path, monkeypatch):
    import types
    m = load()
    monkeypatch.setattr(m, "preflight", lambda *a: {})
    monkeypatch.setattr(m, "SOURCE", tmp_path / "empty-source")
    monkeypatch.setattr(m, "os", types.SimpleNamespace(name="nt", environ={}))
    monkeypatch.setattr(m.shutil, "which", lambda n: n)
    base = tmp_path / "ICT-SMC-Brain"
    base.mkdir()
    active = base / "active.json"
    active.write_text("previous")
    invocations = []
    def fake_run(args, token, env, allow_failure=False):
        args = list(map(str, args))
        invocations.append((args, allow_failure))
        if "audit" in args:
            raise m.subprocess.CalledProcessError(1, args)
        return 0
    monkeypatch.setattr(m, "run", fake_run)
    with pytest.raises(m.subprocess.CalledProcessError):
        m.install(tmp_path, tmp_path, tmp_path)
    assert active.read_text() == "previous"
    assert list(base.iterdir()) == [active]
    audit = [(args, allowed) for args, allowed in invocations if "audit" in args]
    assert len(audit) == 1
    assert "--audit-level=high" in audit[0][0] and "--include=dev" in audit[0][0] and "--omit=dev" not in audit[0][0]
    assert audit[0][1] is False
    assert not any("build" in args for args, _ in invocations)
    assert not any(",media," in arg or "[media]" in arg for args, _ in invocations for arg in args)


def windows_launch_fixture(tmp_path, monkeypatch):
    import types
    m = load()
    monkeypatch.setattr(m, "os", types.SimpleNamespace(name="nt", environ={}, fsync=m.os.fsync, replace=m.os.replace))
    base = tmp_path / "ICT-SMC-Brain"
    release = base / "release-fixture"
    state = {"release": release.name, "dependency_audit": "passed",
             "frontend_dependency_audit": "passed_high_threshold",
             "data": str(tmp_path), "models": str(tmp_path)}
    def save():
        m.atomic_json(base / "active.json", state)
        m.atomic_json(release / "validated.json", state)
    save()
    files = {
        "python": release / "env" / "Scripts" / "python.exe",
        "host": release / "source" / "scripts" / "desktop_host.py",
        "build": release / "source" / "frontend" / ".next" / "BUILD_ID",
        "next": release / "source" / "frontend" / "node_modules" / "next" / "dist" / "bin" / "next",
    }
    for path in files.values():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("fixture")
    calls = []
    monkeypatch.setattr(m, "launch_environment", lambda *a: calls.append("environment") or {})
    monkeypatch.setattr(m.subprocess, "run", lambda args, **kwargs: calls.append((args, kwargs)))
    monkeypatch.setattr(m.subprocess, "CREATE_NEW_PROCESS_GROUP", 0x200, raising=False)
    monkeypatch.setattr(m.subprocess, "DETACHED_PROCESS", 8, raising=False)
    monkeypatch.setattr(m.subprocess, "Popen", lambda *a, **k: pytest.fail("detached fallback must not launch on Windows"))
    return m, base, release, state, files, save, calls


@pytest.mark.parametrize("missing", ["python", "host", "build", "next"])
def test_windows_incomplete_release_fails_before_state_or_fallback(tmp_path, monkeypatch, missing):
    m, _, _, _, files, _, calls = windows_launch_fixture(tmp_path, monkeypatch)
    files[missing].unlink()
    with pytest.raises(ValueError, match="repair before launch"):
        m.launch(tmp_path)
    assert calls == []


@pytest.mark.parametrize("field", ["dependency_audit", "frontend_dependency_audit"])
def test_windows_missing_audit_receipt_fails_before_state(tmp_path, monkeypatch, field):
    m, _, _, state, _, save, calls = windows_launch_fixture(tmp_path, monkeypatch)
    state.pop(field)
    save()
    with pytest.raises(ValueError, match="audit required"):
        m.launch(tmp_path)
    assert calls == []


def test_windows_valid_receipt_starts_only_supervised_desktop(tmp_path, monkeypatch):
    m, _, _, _, files, _, calls = windows_launch_fixture(tmp_path, monkeypatch)
    m.launch(tmp_path)
    assert calls == ["environment", ([str(files["python"]), str(files["host"])], {"env": {}, "check": True})]


def test_windows_empty_build_and_mismatched_receipt_fail_before_state(tmp_path, monkeypatch):
    m, base, _, state, files, _, calls = windows_launch_fixture(tmp_path, monkeypatch)
    files["build"].write_text(" ")
    with pytest.raises(ValueError, match="ID empty"):
        m.launch(tmp_path)
    files["build"].write_text("fixture")
    m.atomic_json(base / "active.json", dict(state, frontend_dependency_audit="other"))
    with pytest.raises(ValueError, match="differs"):
        m.launch(tmp_path)
    assert calls == []


@pytest.mark.parametrize("target", ["build", "host", "python", "next", "manifest"])
def test_windows_redirected_file_fails_before_state(tmp_path, monkeypatch, target):
    m, base, _, _, files, _, calls = windows_launch_fixture(tmp_path, monkeypatch)
    path = base / "active.json" if target == "manifest" else files[target]
    outside = tmp_path / "outside"
    outside.write_bytes(path.read_bytes())
    path.unlink()
    try:
        path.symlink_to(outside)
    except (OSError, NotImplementedError):
        pytest.skip("symbolic links unavailable on this host")
    with pytest.raises(ValueError, match="redirected"):
        m.launch(tmp_path)
    assert calls == []


def test_windows_installer_uses_own_identity_for_missing_build(tmp_path, monkeypatch):
    m, _, _, _, files, _, calls=windows_launch_fixture(tmp_path,monkeypatch)
    files['build'].unlink()
    with pytest.raises(ValueError,match="Validated ICT-SMC Command Center build missing"):
        m.launch(tmp_path)
    assert calls==[]
