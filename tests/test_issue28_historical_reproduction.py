"""Frozen issue #28 historical fixture, not a prospective observation."""
from pathlib import Path
from types import SimpleNamespace
import pytest

from scripts import issue28_historical_reproduction as ref


@pytest.fixture(scope="module")
def report():
    return ref.reproduce()


def test_exact_frozen_inputs_and_prefix_invariance(report):
    assert report["scanner_git_blob"] == "a56cf247cd4d64d2868d8df69626a620ff98396c"
    assert report["fixture_git_blob"] == "f6a2bb1c9396e26dd7a9caf69ed801cd4dd51875"
    assert report["fixture_sha256"] == "73a676342a61bcbd831a3a7b0c6c6170cbdd99cb284a9458c6b566db9a9d506d"
    assert report["canonical_rows_sha256"] == "24353fe5d3bf4247ab4a1608ad0ece6587081d2d8872576c9e7a4320d4d6d8cf"
    assert report["rows"] == report["prefix_checks"] == 500
    assert report["candidate_count"] == 313 and report["candidate_bars"] == 234
    assert report["candidate_manifest_sha256"] == "220efa33d507519fdd677385e6784ca837418ec5f9cda12bbbf50cd312a21a32"
    assert report["conflicting_candidate_bars"] == 34
    assert report["prospective"] is report["execution_authorized"] is report["promotion_allowed"] is False
    assert report["original_js_event_identity_verified"] is False


def test_aggregate_mirror_metrics_reproduced_but_not_promoted(report):
    assert report["matches_reported_rounded_aggregates"] is True
    dev = report["historical_mirror_convention"]["development"]["6"]
    hold = report["historical_mirror_convention"]["heldout"]["6"]
    assert dev["n"] == 46 and hold["n"] == 30
    assert dev["win_rate"] == pytest.approx(25/46)
    assert dev["compounded_return"] == pytest.approx(.08050065984523913)
    assert hold["win_rate"] == pytest.approx(.4)
    assert hold["compounded_return"] == pytest.approx(-.020568057449535382)
    assert report["historical_mirror_convention"]["heldout"]["0"]["compounded_return"] == pytest.approx(-.0027786582015809635)
    assert report["historical_mirror_convention"]["heldout"]["12"]["compounded_return"] == pytest.approx(-.03804011217993952)


def test_delay_and_conflict_controls_remain_separate(report):
    for control in ("existing_conflict_abstention", "strict_after_assumed_availability"):
        assert report[control]["heldout"]["6"]["compounded_return"] < 0
    assert report["historical_mirror_convention"]["heldout"]["6"]["n"] != report["existing_conflict_abstention"]["heldout"]["6"]["n"]
    assert report["strict_after_assumed_availability"]["entry_delay_bars"] == 2
    assert report["historical_mirror_convention"]["entry_delay_bars"] == 1


@pytest.mark.parametrize("kind", ["fixture", "scanner"])
def test_changed_input_rejected_before_scanning(monkeypatch, tmp_path, kind):
    changed = tmp_path/"changed.txt"
    changed.write_bytes(b"not the frozen content\n")
    with pytest.raises(ValueError, match="frozen"):
        ref.reproduce(fixture_path=changed) if kind == "fixture" else ref._verified_lf(changed, ref.SCANNER_SHA256)


def test_crlf_canonicalization_is_expressly_allowed(tmp_path):
    p = tmp_path/"sample.csv"
    original = ref.FIXTURE.read_bytes()
    assert b"\r\n" not in original.replace(b"\r\n",b"\n")
    canonical=original.replace(b"\r\n",b"\n")
    p.write_bytes(canonical.replace(b"\n",b"\r\n"))
    assert ref._verified_lf(p,ref.FIXTURE_SHA256)==canonical


def test_highest_rule_tie_is_deterministic():
    candidates = [
        SimpleNamespace(detected_at=1, evidence_score=55, setup_type="a", direction="bearish", setup_id="1"),
        SimpleNamespace(detected_at=1, evidence_score=75, setup_type="z", direction="bullish", setup_id="2"),
        SimpleNamespace(detected_at=1, evidence_score=75, setup_type="b", direction="bearish", setup_id="3"),
    ]
    assert ref._highest(candidates)==ref._highest(reversed(candidates))==[candidates[2]]
