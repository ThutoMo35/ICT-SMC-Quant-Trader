"""Causal retrieval and strictly separated historical screening."""
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from ict_smc_quant.case_memory import CaseMemory, SetupContext, market_vector
from ict_smc_quant.continuous_learning import Outcome
from ict_smc_quant.contracts import MarketBar
from scripts.evaluate_setup_memory import check_runtime, load_bars, screen, segments

T = datetime(2026, 1, 1, tzinfo=timezone.utc)
SEC = timedelta(seconds=1)
KEY = SetupContext("EURUSD", "SIM", "15m", "v1", "buy", 4, "erl_sweep_reversal", "range")
VECTOR = (0.2, 0.0, 0.5)


def observation(i, value):
    return Outcome(str(i), "ict_smc", "EURUSD", "range", T+(i-1)*SEC, T+i*SEC, value,
                   "SIM", "15m", "v1",KEY.setup_type,KEY.side,KEY.horizon_bars)


def test_ranking_uses_features_only_and_strictly_matured_cases():
    memory = CaseMemory()
    memory.remember(KEY, (.9, 1.3, -1.8), observation(0, 1))
    for i in range(1, 32):
        memory.remember(KEY, VECTOR, observation(i, -.001 if i <= 30 else .9))
    matches = memory.retrieve(KEY, VECTOR, T+31*SEC)
    assert matches["count"] == 30
    assert matches["observation_ids"] == [str(i) for i in range(30, 0, -1)]
    assert matches["positive"] == 0 and matches["mean_return_bps"] == pytest.approx(-10)
    assert matches["execution_authorized"] is False
    early = memory.retrieve(KEY, VECTOR, T+29*SEC)
    assert early["status"] == "insufficient_history" and early["mean_return_bps"] is None


@pytest.mark.parametrize("change", [
    {"instrument": "GBPUSD"}, {"venue": "OTHER"}, {"timeframe": "1h"},
    {"side": "sell"}, {"version": "v2"}, {"horizon_bars": 1},
    {"regime": "range_breakout"}, {"setup_type": "bos_continuation"},
])
def test_exact_context_isolation(change):
    memory = CaseMemory()
    memory.remember(KEY, VECTOR, observation(0, .01))
    assert memory.retrieve(replace(KEY, **change), VECTOR, T+SEC)["count"] == 0


def test_reject_duplicate_malformed_or_inconsistent_evidence():
    memory = CaseMemory()
    memory.remember(KEY, VECTOR, observation(1, .01))
    with pytest.raises(ValueError, match="duplicate"):
        memory.remember(KEY, VECTOR, observation(1, -.01))
    with pytest.raises(ValueError, match="order"):
        memory.remember(KEY, VECTOR, observation(0, -.01))
    with pytest.raises(ValueError):
        memory.remember(KEY, VECTOR, replace(observation(2, .01), instrument="Y"))
    with pytest.raises(ValueError):
        memory.remember(KEY, VECTOR, observation(2, float("nan")))
    with pytest.raises(ValueError):
        market_vector(dict(efficiency=.1, gap_atr=0, jump_atr=float("nan")))


def test_recent_window_excludes_evicted_case():
    memory = CaseMemory()
    memory.remember(KEY, VECTOR, observation(0, 1))
    for i in range(1, 129):
        memory.remember(KEY, (.4, .4, .4), observation(i, 0))
    assert "0" not in memory.retrieve(KEY, VECTOR, T+129*SEC)["observation_ids"]


def test_file_clock_reverses_descending_and_splits_at_breaks(tmp_path):
    p = tmp_path / "EURUSDM15.csv"
    rows = [f"{T+timedelta(minutes=15*i):%Y-%m-%d,%H:%M},1,2,1,2,100,3\n"
            for i in range(51) if i != 20]
    p.write_text("".join(reversed(rows)))
    bars = load_bars(p)
    assert [len(s) for s in segments(bars)] == [20, 30]
    assert all(b.volume_type == "unknown" for b in bars)
    p.write_text("".join(rows + rows[:1]))
    with pytest.raises(ValueError):
        load_bars(p)


def test_chronological_screen_purges_overlaps_and_does_not_learn_holdout():
    # Successive lower lows trigger a sweep on every bar. Flat closes mean zero gross.
    bars = []
    for i in range(400):
        t = T + timedelta(minutes=15*i)
        bars.append(MarketBar("EURUSD", "FILE", "15m", t, t+timedelta(minutes=15),
                              100, 101, 99-i/1000, 100))
    result = screen(bars, cost_bps=1)
    assert result["training"] == 74
    assert result["holdout"] == result["covered"] == {"n": 19, "mean_bps": -1, "positive": 0}
    assert result["positive_memory"]["n"] == 0
    assert check_runtime(bars[320:], 1) == {"windows": 30, "reasons": {"insufficient_evidence": 30}}
    # Create favorable labels and keep the input vector bucket constant.
    changed = bars[:320] + [replace(b, open=99.99) for b in bars[320:]]
    out = screen(changed, cost_bps=.01)
    assert out["holdout"]["positive"] == 19 and out["positive_memory"]["n"] == 0
