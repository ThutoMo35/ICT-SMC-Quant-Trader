from pathlib import Path
from scripts.build_validation_summary import build
from ict_smc_quant.validation_status import validation_summary

def test_bundled_summary_matches_actual_historical_report_projection():
    actual=validation_summary()
    generated=build(Path(__file__).resolve().parent.parent)
    assert actual==generated
    assert actual["strategy"]["qualified"]==actual["trailing"]["qualified_plateaus"]==0
    assert not actual["predictive"]["predictive_gate_passed"]
    assert not actual["execution_authorized"] and not actual["forward_profitability_verified"]

def test_packaged_projection_hashes_git_text_invariant_to_windows_checkout(tmp_path):
    root=Path(__file__).resolve().parent.parent
    directory=tmp_path/"docs"/"research";directory.mkdir(parents=True)
    for item in validation_summary()["sources"]:
        name=item["report"]
        raw=(root/"docs"/"research"/name).read_bytes()
        (directory/name).write_bytes(raw.replace(b"\r\n",b"\n").replace(b"\n",b"\r\n"))
    assert build(tmp_path)==validation_summary()
