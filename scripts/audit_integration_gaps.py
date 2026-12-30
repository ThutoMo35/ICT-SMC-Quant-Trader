"""Read-only integration triage for the development checkout. Requires .[test]."""
import csv
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
# Layer IDs in the acceptance matrix. Use existing behavioral tests, including
# negative cases. This subset is a quick diagnosis, never a release decision.
PROBES = {
    "A01": ("unified_runtime", "integration_gaps", "gap_audit"),
    "A02": ("tick_data", "data_pipeline"),
    "A03": ("feed_crosscheck", "regime_shocks"),
    "A04": ("temporal", "timezone_preferences"),
    "A05": ("precision_calendar", "footprint"),
    "A06": ("valid_zones", "scalp_swing_hybrid"),
    "A07": ("causal_precision_skill", "case_memory"),
    "A08": ("continuous_learning", "pdca_plan_do"),
    "A09": ("interoperability", "event_graph"),
    "A10": ("execution_engine", "execution_safety"),
    "A11": ("selection_bias",),
    "A12": ("adaptive_exposure", "currency"),
    "A13": ("risk_boundary", "reservations", "durable_risk"),
    "A14": ("demo_order_check", "demo_ledger"),
    "A15": ("timed_exit", "paper_entries"),
    "A16": ("paper_ledger", "paper_receipt_attribution"),
    "A17": ("paper_coverage", "prospective_benchmark"),
    "A18": ("paper_performance_endpoint",),
    "A19": ("secret_broker", "broker_eligibility"),
    "A20": ("state_recovery",),
    "A21": ("install_location", "desktop_ports"),
    "A22": ("task_manager",),
    "A23": ("demo_readiness", "validation_status"),
}


def inspect_matrix(root):
    matrix = root/"docs/institutional-programme/layer_acceptance_matrix.csv"
    with matrix.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    layers = {row["ID"]: row for row in rows}
    if len(layers) != len(rows) or not PROBES.keys() <= layers.keys():
        raise ValueError("missing or duplicate acceptance layer")
    findings = []
    for row in rows:
        if row["ID"] not in PROBES:
            findings.append({"layer": row["ID"], "kind": "unmapped_layer"})
        names = re.findall(r"[\w/]+\.py\b", row["Evidence / exact components"])
        for name in sorted(set(names)):
            if not any((root/directory/name).is_file() for directory in ("src/ict_smc_quant", "scripts", ".")):
                findings.append({"layer": row["ID"], "kind": "missing_reference", "path": name})
    return layers, findings


def audit(root=ROOT):
    layers, findings = inspect_matrix(root)
    suites = {f"test_{name}": layer for layer, names in PROBES.items() for name in names}
    paths = []
    for suite, layer in suites.items():
        path = f"tests/{suite}.py"
        if (root/path).is_file():
            paths.append(path)
        else:
            findings.append({"layer": layer, "kind": "missing_suite", "path": path})
    # Use isolated simulator fixtures. Never open a user's telemetry database.
    passed = 0
    seen = set()
    with tempfile.TemporaryDirectory() as directory:
        report = Path(directory)/"checks.xml"
        env = dict(os.environ, PYTHONPATH=str(root/"src"), PYTEST_ADDOPTS="",
                   ICTSMC_TASK_HISTORY_DB=str(Path(directory)/"diagnostics.sqlite3"))
        if not paths:
            raise ValueError("no integration probes available")
        run = subprocess.run([sys.executable, "-m", "pytest", "-q", "--tb=short",
                              f"--junitxml={report}", *paths], cwd=root, env=env,
                             stdout=sys.stderr, timeout=180)
        if not report.is_file():
            raise RuntimeError("pytest produced no test evidence")
        for case in ET.parse(report).iter("testcase"):
            parts = case.get("classname", "").split(".")
            suite = next((k for k in parts if k in suites), None)
            if suite:
                selector = "::".join([f"tests/{suite}.py", *parts[parts.index(suite)+1:], case.get("name")])
            else:
                # Collection failures can precede assignment of a class name.
                suite = Path(case.get("name", "")).stem
                if suite not in suites or case.find("error") is None:
                    raise ValueError("unmapped integration test")
                selector = f"tests/{suite}.py"
            seen.add(suite)
            issue = next((tag for tag in ("error", "failure", "skipped") if case.find(tag) is not None), None)
            if issue:
                findings.append({"layer": suites[suite], "kind": issue, "test": selector})
            else:
                passed += 1
        for suite in sorted(suites.keys() - seen):
            if f"tests/{suite}.py" in paths:
                findings.append({"layer": suites[suite], "kind": "no_results", "suite": suite})
        if run.returncode and not any(f["kind"] in ("failure", "error") for f in findings):
            raise RuntimeError(f"incomplete pytest run ({run.returncode})")
    for f in findings:
        f["priority"] = layers[f["layer"]]["Priority"]
    findings.sort(key=lambda f: (f["priority"], f["kind"] not in ("failure", "error"), f["layer"]))
    return dict(layers_checked_for_references=len(layers), layers_probed=sorted(PROBES),
                passed=passed, findings=findings, next_review=next(iter(findings), None),
                execution_authorized=False, promotion_authorized=False)


if __name__ == "__main__":
    result = audit()
    print(json.dumps(result, sort_keys=True, indent=2))
    sys.exit(1 if result["findings"] else 0)
