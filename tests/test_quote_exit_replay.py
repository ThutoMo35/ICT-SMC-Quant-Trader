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


@pytest.mark.parametrize("direction", [1, -1])
@pytest.mark.parametrize("first", [1000, 1001, 4999])
@pytest.mark.parametrize("extra", [False, True])
def test_entry_must_exist_strictly_before_episode_horizon(direction, first, extra):
    times = [first] + ([first + 100] if extra else [])
    r = replay_episode(times, [100]*len(times), [100.05]*len(times),
                       start_ms=0, end_ms=1000, direction=direction, atr=2/3)
    assert all(o.status == "missing_entry_or_exit" for o in r.values())
    assert all(o.entry is None and o.exit is None and o.net_bps == () for o in r.values())


@pytest.mark.parametrize("direction", [1, -1])
@pytest.mark.parametrize("dtype,lo,hi", [
    ("int64", -(2**63), 2**63-1),
    ("uint64", 0, 2**64-1),
    ("int32", -(2**31), 2**31-1),
    ("int16", -(2**15), 2**15-1),
])
def test_large_monotonic_gap_cannot_overflow(direction, dtype, lo, hi):
    r = replay_episode(np.array([lo, hi], dtype=dtype), [100, 101], [100.05, 101.05],
                       start_ms=lo, end_ms=hi, direction=direction, atr=2/3)
    assert all(o.status == "uncovered_quote_gap" for o in r.values())
    assert all(o.entry is None and o.net_r == () for o in r.values())


@pytest.mark.parametrize("base", [2**53, 2**63, 2**64-10])
def test_unsigned_timestamp_selection_retains_single_ms_precision(base):
    ts = np.array([base, base+1, base+2, base+3], dtype=np.uint64)
    r = replay_episode(ts, [90, 100, 100.5, 101], [90.05, 100.05, 100.55, 101.05],
                       start_ms=base+1, end_ms=base+3, direction=1, atr=2/3, max_gap_ms=1)
    assert r["timed_reference"].entry == 100.05
    assert r["timed_reference"].exit == 101
    assert r["timed_reference"].exit_time_ms == base+3


def test_unsigned_endpoint_gap_not_rounded_down_to_zero():
    base = 2**63
    r = replay_episode(np.array([base+2, base+3, base+4], dtype=np.uint64),
                       [100]*3, [100.05]*3, start_ms=base, end_ms=base+4,
                       direction=1, atr=2/3, max_gap_ms=1)
    assert all(o.status == "missing_entry_or_exit" for o in r.values())


@pytest.mark.parametrize("dtype,base", [("int64", -2), ("uint64", 2**64-10)])
def test_exact_horizon_and_equal_ms_quote_order_preserved(dtype, base):
    t = np.array([base, base+1, base+1, base+2], dtype=dtype)
    r = replay_episode(t, [100, 98, 103, 103], [100.05, 98.05, 103.05, 103.05],
                       start_ms=base, end_ms=base+2, direction=1, atr=2/3, max_gap_ms=1)
    assert r["fixed_protection"].status == "stop"
    assert r["fixed_protection"].exit_time_ms == base+1
    assert r["timed_reference"].exit_time_ms == base+2


def test_cross_signed_zero_gap_exact_boundary():
    r = replay_episode(np.array([-2, 3], dtype=np.int64), [100, 101], [100.05, 101.05],
                       start_ms=-2, end_ms=3, direction=1, atr=2/3, max_gap_ms=5)
    assert r["timed_reference"].status == "time_exit"
    assert r["timed_reference"].exit_time_ms == 3


def test_arbitrary_python_integer_endpoint_and_gap_bound():
    # Even if the declared tolerance exceeds the entire uint64 range, both
    # entry and exit timestamps must be supported by unambiguous observations.
    hi = 2**64-1
    r = replay_episode(np.array([0, hi],dtype=np.uint64), [100, 101], [100.05,101.05],
                       start_ms=-1, end_ms=hi, direction=1, atr=2/3, max_gap_ms=2**65)
    assert r["timed_reference"].entry == 100.05
    assert r["timed_reference"].exit_time_ms == hi
    missing = replay_episode(np.array([0, hi],dtype=np.uint64), [100,101],[100.05,101.05],
                             start_ms=0, end_ms=hi+1, direction=1, atr=2/3, max_gap_ms=2**65)
    assert all(o.status == "missing_entry_or_exit" for o in missing.values())


@pytest.mark.parametrize("dtype,lo,hi", [
    ("int64", -(2**63), 2**63-1), ("uint64", 0, 2**64-1),
    ("int32", -(2**31), 2**31-1), ("uint16", 0, 2**16-1),
])
def test_timestamp_gate_matches_integer_oracle(dtype, lo, hi):
    import random
    rng = random.Random(983)
    # Oracle uses independent linear search and exact arbitrary-precision
    # differences; include both dense and sparse paths, including endpoints.
    for _ in range(250):
        anchor = rng.choice((lo, lo+128, hi-128, 0 if lo < 0 else 128))
        dense = [min(hi, max(lo, anchor+rng.randrange(-64,64))) for _ in range(6)]
        sparse = [rng.randrange(lo,hi+1) for _ in range(6)]
        t = sorted(rng.choice((dense,sparse,dense+sparse)))
        s = rng.choice(t)+rng.randrange(-2,3)
        e = rng.choice(t)+rng.randrange(-2,3)
        if e <= s:
            e = s+1
        cap = rng.choice((1, 5, 64, hi-lo, hi-lo+1))
        i = next((k for k,x in enumerate(t) if x>=s), len(t))
        j = next((k for k,x in enumerate(t) if x>=e), len(t))
        if i >= j or j == len(t) or t[i]-s > cap or t[j]-e > cap:
            expected = "missing_entry_or_exit"
        elif any(y-x>cap for x,y in zip(t[i:j],t[i+1:j+1])):
            expected = "uncovered_quote_gap"
        else:
            expected = "time_exit"
        r = replay_episode(np.array(t,dtype=dtype), [100]*len(t), [100.05]*len(t),
                           start_ms=s,end_ms=e,direction=1,atr=2/3,max_gap_ms=cap)
        assert r["timed_reference"].status == expected
        if expected == "time_exit":
            assert r["timed_reference"].exit_time_ms == t[j]
        else:
            assert all(o.status == expected and o.entry is None for o in r.values())
