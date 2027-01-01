"""Reproduce issue #28's already-viewed historical aggregate, not a forward run.

No network, credential storage, broker adapter, or prospective ledger access.
The current scanner must be the frozen byte-equivalent Git blob. The
highest-score convention below is confined to this historical comparison;
the existing conflict-abstention replay and the trading runtime are unchanged.
"""
from collections import defaultdict
from datetime import datetime, timezone
from hashlib import sha1, sha256
import csv
import inspect
import io
import json
from pathlib import Path

from ict_smc_quant import contracts, historical_data, replay, scanner
from ict_smc_quant.historical_data import parse_binance_usdm_klines
from ict_smc_quant.replay import evaluate

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests/fixtures/binance_btcusdt_15m_20261220_20261225.csv"
FIXTURE_SHA256 = "73a676342a61bcbd831a3a7b0c6c6170cbdd99cb284a9458c6b566db9a9d506d"
SCANNER_SHA256 = "59d873dadce4fce84df509e770e9e1a80ef55bbe740da2875cccf4cf772eee5c"

SCANNER_BLOB = "a56cf247cd4d64d2868d8df69626a620ff98396c"
FIXTURE_BLOB = "f6a2bb1c9396e26dd7a9caf69ed801cd4dd51875"
EXPECTED = {
    "development": {"n": 46, "win_pct": 54.35, "return_pct": 8.05, "drawdown_pct": 2.85},
    "heldout": {"n": 30, "win_pct": 40.00, "return_pct": -2.06, "drawdown_pct": 4.97},
    "heldout_0_return_pct": -.28,
    "heldout_12_return_pct": -3.80,
}


def _verified_lf(path, expected):
    """Git checkout line endings may differ; normalize CRLF, not content."""
    if path.is_symlink() or path.stat().st_size > 256_000:
        raise ValueError("unsafe frozen input")
    canonical = path.read_bytes().replace(b"\r\n", b"\n")
    if sha256(canonical).hexdigest() != expected:
        raise ValueError("frozen input SHA256 mismatch")
    return canonical


def _git_blob(content):
    return sha1(b"blob " + str(len(content)).encode("ascii") + b"\0" + content).hexdigest()


def _highest(candidates):
    """Single highest evidence candidate per candle, deterministic tie-break.

    This recreates the stated mirror convention only. It is not the
    existing replay's opposite-direction abstention rule.
    """
    groups = defaultdict(list)
    for candidate in candidates:
        groups[candidate.detected_at].append(candidate)
    return [min(groups[t], key=lambda c: (-c.evidence_score, c.setup_type, c.direction, c.setup_id))
            for t in sorted(groups)]


def _windows(bars, candidates, delay):
    # Candidate indices [20,296) and [300,496) under next-open delay:
    # the four exit bars may complete before, but never beyond, the
    # respective [20,300) or [300,500) evaluation boundaries.
    result = {"entry_delay_bars": delay}
    for name, start, end in (("development", 20, 300), ("heldout", 300, 500)):
        result[name] = {str(cost): evaluate(bars, candidates, start, end, cost, delay=delay)
                        for cost in (0, 6, 12)}
    return result


def _matches(mirror):
    for name in ("development", "heldout"):
        row, expected = mirror[name]["6"], EXPECTED[name]
        if (row["n"] != expected["n"]
                or round(100*row["win_rate"], 2) != expected["win_pct"]
                or round(100*row["compounded_return"], 2) != expected["return_pct"]
                or round(100*row["max_closed_trade_drawdown"], 2) != expected["drawdown_pct"]):
            return False
    return (round(100*mirror["heldout"]["0"]["compounded_return"], 2) == EXPECTED["heldout_0_return_pct"]
            and round(100*mirror["heldout"]["12"]["compounded_return"], 2) == EXPECTED["heldout_12_return_pct"])


def reproduce(*, fixture_path=FIXTURE):
    fixture = _verified_lf(Path(fixture_path), FIXTURE_SHA256)
    source_path = Path(inspect.getsourcefile(scanner))
    source = _verified_lf(source_path, SCANNER_SHA256)
    if _git_blob(fixture) != FIXTURE_BLOB or _git_blob(source) != SCANNER_BLOB:
        raise ValueError("frozen Git blob mismatch")
    rows = list(csv.reader(io.StringIO(fixture.decode("utf-8"))))[1:]
    batch = parse_binance_usdm_klines(
        rows, symbol="BTCUSDT", interval="15m",
        retrieved_at=datetime(2026, 12, 26, tzinfo=timezone.utc),
        require_contiguous=True,
    )
    bars = batch.bars
    if len(bars) != 500 or not batch.quality.contiguous or batch.quality.excluded_unavailable_rows:
        raise ValueError("frozen fixture coverage mismatch")
    candidates = scanner.scan_bars(bars)
    for k in range(1, len(bars)+1):
        # Check every prefix, not solely the end of each split.
        if scanner.scan_bars(bars[:k]) != [c for c in candidates if c.detected_at <= bars[k-1].timestamp]:
            raise ValueError("frozen scanner prefix invariance failed")
    groups = defaultdict(set)
    for c in candidates:
        groups[c.detected_at].add(c.direction)
    selected = _highest(candidates)
    candidate_manifest = [
        [c.setup_id, c.detected_at.isoformat(), c.setup_type, c.direction, c.evidence_score]
        for c in candidates
    ]
    manifest_digest = sha256(json.dumps(candidate_manifest, separators=(",", ":"), allow_nan=False).encode()).hexdigest()
    supporting_hashes = {
        module.__name__: sha256(Path(inspect.getsourcefile(module)).read_bytes().replace(b"\r\n", b"\n")).hexdigest()
        for module in (contracts, historical_data, replay)
    }
    mirror = _windows(bars, selected, 1)
    return {
        "mode": "historical_issue28_reproduction_not_prospective",
        "prospective": False, "execution_authorized": False,
        "promotion_allowed": False, "original_js_event_identity_verified": False,
        "scanner_git_blob": _git_blob(source), "scanner_sha256": sha256(source).hexdigest(),
        "fixture_git_blob": _git_blob(fixture), "fixture_sha256": sha256(fixture).hexdigest(),
        "canonical_rows_sha256": batch.content_sha256,
        "rows": len(bars), "prefix_checks": len(bars),
        "candidate_count": len(candidates), "candidate_bars": len(groups),
        "candidate_manifest_sha256": manifest_digest, "supporting_source_sha256": supporting_hashes,
        "conflicting_candidate_bars": sum(len(g)>1 for g in groups.values()),
        "rule_version": scanner.ScannerConfig().rule_version,
        "first_open": bars[0].timestamp.isoformat(), "last_open": bars[-1].timestamp.isoformat(),
        "assumed_candle_availability": batch.availability_policy,
        "reported_mirror_rounded_aggregates": EXPECTED,
        "matches_reported_rounded_aggregates": _matches(mirror),
        "historical_mirror_convention": mirror,
        "existing_conflict_abstention": _windows(bars, candidates, 1),
        "strict_after_assumed_availability": _windows(bars, selected, 2),
        "limitations": [
            "The original issue supplies aggregate mirror results, not its exact per-candidate outputs.",
            "Next-open historical scores assume entry before close-plus-1s availability; delay 2 is a separate control.",
            "No original prospective raw responses or historical client arrival times are certified.",
            "No stop loss, funding, slippage or account sizing; fixed cost unit-notional proxy only.",
        ],
    }


if __name__ == "__main__":
    print(json.dumps(reproduce(), indent=2, allow_nan=False))
