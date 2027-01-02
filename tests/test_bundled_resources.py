"""The installed application must carry its own fixed research fixtures."""
from pathlib import Path
from hashlib import sha256
import ict_smc_quant.replay as replay

def test_packaged_research_fixtures_match_fixed_reference():
    resource=Path(replay.__file__).resolve().parent/"resources"/"walk_forward"
    fixture=Path(__file__).resolve().parent/"fixtures"/"walk_forward"
    for file in sorted(fixture.glob("btc_*.csv")):
        assert sha256((resource/file.name).read_bytes()).digest()==sha256(file.read_bytes()).digest()
    assert len(list(resource.glob("btc_*.csv")))==4

def test_replay_works_without_checkout_working_directory(tmp_path,monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("ICT_SMC_SOURCE_DIR",raising=False)
    assert len(replay._bundled_rows())==11136
