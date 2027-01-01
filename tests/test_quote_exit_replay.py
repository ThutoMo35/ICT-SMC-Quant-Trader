import pytest

np = pytest.importorskip("numpy")
from ict_smc_quant.quote_exit_replay import replay_episode


def replay(bids, asks=None, times=None, direction=1, atr=2/3):
    asks = asks if asks is not None else [x+.05 for x in bids]
    times = times if times is not None else list(range(0, len(bids)*1000, 1000))
    return replay_episode(times,bids,asks,start_ms=0,end_ms=3000,direction=direction,atr=atr)


def test_stop_gap_executable_and_target_limit():
    r = replay([100, 98, 103, 103])
    assert r["fixed_protection"].status == "stop"
    assert r["fixed_protection"].exit == 98
    assert r["fixed_protection"].net_r[0] < -1
    r = replay([100, 103, 98, 98])
    assert r["fixed_protection"].status == "target"
    assert r["fixed_protection"].exit == pytest.approx(102.05)
    assert r["timed_reference"].exit == 98


def test_break_even_ratchets_only_after_arm_and_fee():
    r = replay([100, 101.2, 100.15, 102.2])
    assert r["break_even"].status == "break_even_stop"
    assert r["break_even"].exit == 100.15
    assert r["fixed_protection"].status == "target"
    assert r["break_even"].net_bps[-1] < 0  # stop slippage not magically reimbursed


def test_sell_uses_ask_to_exit_and_same_timestamp_file_order():
    r = replay([100, 101.9, 97, 97], [100.05,102,97.1,97.1],
               [0,1000,1000,3000],direction=-1)
    assert r["fixed_protection"].status == "stop"
    assert r["fixed_protection"].exit == 102


def test_missing_out_of_order_and_spread_gate():
    for t in ([0,2000,1000,3000],[0,1000,2000,10000]):
        r = replay([100,101,102,103],times=t)
        assert all(o.entry is None for o in r.values())
    r = replay([100,101,102,103], [100.5,101.1,102.1,103.1])
    assert r["spread_gated_fixed"].status == "spread_abstention"
    assert r["fixed_protection"].status != "spread_abstention"


@pytest.mark.parametrize("direction,bids,asks", [
    (1, [90, 100], [100, 101]),
    (-1, [100, 90], [110, 91]),
])
def test_entry_quote_already_through_protection_is_unscored(direction, bids, asks):
    r = replay_episode([0, 1000], bids, asks, start_ms=0, end_ms=1000,
                       direction=direction, atr=2/3)
    assert all(o.status == "entry_protection_crossed" for o in r.values())
    assert all(o.entry is None and o.net_r == () for o in r.values())
