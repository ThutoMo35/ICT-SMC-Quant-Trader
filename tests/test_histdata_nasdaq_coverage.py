from datetime import datetime,timezone
from zipfile import ZipFile
import pytest
from ict_smc_quant.histdata_coverage import load_january_nsx, coverage_summary
from ict_smc_quant.tick_data import sha256_file

STEM="DAT_ASCII_NSXUSD_T_202401"
ROWS=["20240101 000000000,100,100.1,0","20240101 000030000,101,101.1,0"]

def make(tmp_path, rows=ROWS, extra=None):
    path=tmp_path/"fixture.zip"
    with ZipFile(path,"w") as z:
        z.writestr(STEM+".csv","\n".join(rows)+"\n")
        z.writestr(STEM+".txt","fixture status")
        if extra:z.writestr(extra,"unexpected")
    return path,sha256_file(path)

def test_source_scope_clock_and_coverage(tmp_path):
    p,d=make(tmp_path)
    a=load_january_nsx(p,d)
    assert a.instrument=="NSXUSD" and a.venue=="HistData"
    assert a.receipt(0).quote.timestamp==datetime(2024,1,1,5,tzinfo=timezone.utc)
    s=coverage_summary(a)
    assert s["tick_count"]==2 and s["completed_bid_bars"]["D1"]==0
    assert s["spread_bps"]["median"]>0
    assert not s["execution_authorized"] and not s["broker_parity_verified"]

@pytest.mark.parametrize("row",["20240101 000000000,100,100.1,0",
                                "20231231 235959999,100,100.1,0",
                                "20240101 000030000,100,99,0",
                                "20240101 000030000,nan,100,0",
                                "20240101 000030000,100,100.1,nan",
                                "20240101 000030xx0,100,100.1,0",
                                "20240101 000030000,100,100.1,0,0"])
def test_reject_invalid_quote(tmp_path,row):
    p,d=make(tmp_path,[ROWS[0],row])
    with pytest.raises(ValueError):load_january_nsx(p,d)

def test_hash_and_member_scope(tmp_path):
    p,d=make(tmp_path)
    with pytest.raises(ValueError,match="hash"):load_january_nsx(p,"a"*64)
    p,d=make(tmp_path,extra="unexpected.csv")
    with pytest.raises(ValueError,match="members"):load_january_nsx(p,d)

def test_empty_archive_rejected(tmp_path):
    p,d=make(tmp_path,[])
    with pytest.raises(ValueError):load_january_nsx(p,d)
