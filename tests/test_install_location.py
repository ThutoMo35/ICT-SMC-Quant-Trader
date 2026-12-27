import importlib.util
from pathlib import Path
import pytest

def load():
    path = Path(__file__).resolve().parents[1] / "scripts" / "install_environment.py"
    spec = importlib.util.spec_from_file_location("installer_location_test", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

def test_selected_location(tmp_path):
    m = load()
    m.configure_location(tmp_path)
    assert m.ENV == tmp_path.resolve() / ".ict-smc-env"
    assert m.STATE.parent == m.ENV
    assert not m.ENV.exists()

def test_missing_location(tmp_path):
    with pytest.raises(OSError):
        load().configure_location(tmp_path / "missing")

def test_unowned_environment_preserved(tmp_path):
    m = load()
    m.configure_location(tmp_path)
    m.ENV.mkdir()
    with pytest.raises(SystemExit):
        m.uninstall()
    assert m.ENV.exists()
