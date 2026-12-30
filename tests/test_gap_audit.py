"""Fault injection for the scheduled integration checks. No nested suite run."""
import csv
import importlib.util
from pathlib import Path
from types import SimpleNamespace

import pytest

spec = importlib.util.spec_from_file_location(
    "audit_integration_gaps", Path(__file__).resolve().parents[1]/"scripts"/"audit_integration_gaps.py")
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)


def test_matrix_covers_registered_layers_and_existing_components():
    layers, missing = audit.inspect_matrix(audit.ROOT)
    assert not missing
    assert set(layers) == set(audit.PROBES)
    suites = [name for names in audit.PROBES.values() for name in names]
    assert all(audit.PROBES.values()) and len(suites) == len(set(suites))
    assert all((audit.ROOT/"tests"/f"test_{name}.py").is_file() for name in suites)


def test_missing_skipped_empty_and_failed_results_are_actionable(tmp_path, monkeypatch):
    matrix = tmp_path/"docs/institutional-programme"
    matrix.mkdir(parents=True)
    with (matrix/"layer_acceptance_matrix.csv").open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["ID", "Priority", "Evidence / exact components"])
        writer.writerows([["A01", "P0", "missing.py"], ["A02", "P1", ""], ["A03", "P0", ""]])
    monkeypatch.setattr(audit, "PROBES", {"A01": ("probe", "gone"), "A02": ("empty",)})
    (tmp_path/"tests").mkdir()
    for name in ("probe", "empty"):
        (tmp_path/"tests"/f"test_{name}.py").touch()

    def run(cmd, **kwargs):
        report = next(x.split("=", 1)[1] for x in cmd if x.startswith("--junitxml="))
        Path(report).write_text("""<testsuite>
            <testcase classname="test_probe" name="test_ok" />
            <testcase classname="test_probe" name="test_optional"><skipped/></testcase>
            <testcase classname="test_probe.TestCase" name="test_bad"><failure/></testcase>
            </testsuite>""")
        return SimpleNamespace(returncode=1)

    monkeypatch.setattr(audit.subprocess, "run", run)
    result = audit.audit(tmp_path)
    assert result["passed"] == 1 and result["next_review"]["test"] == "tests/test_probe.py::TestCase::test_bad"
    assert {f["kind"] for f in result["findings"]} == {
        "failure", "skipped", "missing_reference", "missing_suite", "no_results", "unmapped_layer"}
    assert not result["execution_authorized"] and not result["promotion_authorized"]
    monkeypatch.setattr(audit.subprocess, "run", lambda *a, **kw: SimpleNamespace(returncode=2))
    with pytest.raises(RuntimeError, match="no test evidence"):
        audit.audit(tmp_path)
