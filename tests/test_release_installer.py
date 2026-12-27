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
