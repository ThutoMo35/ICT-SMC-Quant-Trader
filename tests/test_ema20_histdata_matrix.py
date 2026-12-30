"""Check the complete predeclared matrix, without fetching any archive."""
import sys
from pathlib import Path
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
try:
    from ema20_histdata_matrix import SCENARIOS, EXPECTED, CLOCK_SHA, validate_matrix
finally:
    sys.path.pop(0)


def rows():
    return [dict(month=m, variant=v, spread_multiplier=s,
                 archive_sha256=EXPECTED[m], clock_review_sha256=CLOCK_SHA,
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
