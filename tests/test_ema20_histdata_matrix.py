"""Check the complete predeclared matrix, without fetching any archive."""
import sys
from pathlib import Path
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
try:
    from ema20_histdata_matrix import SCENARIOS, EXPECTED, CLOCK_SHA, XAU_EXPECTED, XAU_CLOCK_SHA, validate_matrix, study
finally:
    sys.path.pop(0)


def rows():
    return [dict(month=m, variant=v, spread_multiplier=s,
                 archive_sha256=EXPECTED[m], clock_review_sha256=CLOCK_SHA,
                 instrument="EURUSD",quote_granularity_assumption=.00001,broker_tick_spec_verified=False,
                 execution_authorized=False, promotion_allowed=False,
                 tick_count=100, completed_bid_bars=1, gap_count_gt_60s=0)
            for m,v,s in SCENARIOS]


def test_fixed_complete_development_matrix():
    r=rows()
    assert len(r)==20
    assert validate_matrix(r)==r
    with pytest.raises(ValueError): validate_matrix(r[:-1])
    with pytest.raises(ValueError): validate_matrix(r[1:]+r[:1])
    with pytest.raises(ValueError): validate_matrix(r[:-1]+[r[0]])


@pytest.mark.parametrize("key,value",[
    ("archive_sha256","wrong"),("clock_review_sha256","wrong"),
    ("execution_authorized",True),("promotion_allowed",True),
    ("tick_count",101),("completed_bid_bars",2),("gap_count_gt_60s",1),
])
def test_reject_mismatched_provenance_or_coverage(key,value):
    r=rows()
    r[1][key]=value
    with pytest.raises(ValueError): validate_matrix(r)


def test_gold_matrix_uses_its_own_source_clock_and_granularity():
    r=rows()
    for row in r:
        row.update(instrument="XAUUSD",archive_sha256=XAU_EXPECTED[row["month"]],
                   clock_review_sha256=XAU_CLOCK_SHA,quote_granularity_assumption=.001)
    assert validate_matrix(r,"XAUUSD")==r
    with pytest.raises(ValueError): validate_matrix(r,"EURUSD")
    with pytest.raises(ValueError): study("WTIUSD")
    r[0]["quote_granularity_assumption"]=.00001
    with pytest.raises(ValueError): validate_matrix(r,"XAUUSD")
