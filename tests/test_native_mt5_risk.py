import pytest
from ict_smc_quant.native_mt5_risk import prepare,verify,VERSION,SCRIPT

NOW=1700000000

@pytest.fixture
def env(tmp_path):
    common=tmp_path/"Common"/"Files";common.mkdir(parents=True)
    data=tmp_path/"terminal";(data/"MQL5"/"Scripts").mkdir(parents=True)
    return common,data

def start(env,server="MetaQuotes-Demo"):
    r=prepare(*env,server=server,login="1234",now=NOW)
    assert not r["order_authority"]
    return r["challenge"]

def reply(env,nonce,rows=None,**patch):
    if rows is None:rows=[
        "P|1|XAUUSD|buy|0.5|3500|3490|3600|3505|3505.2|1700000000000|known|500|750",
        "O|2|EURUSD|sell|0.1|1.2|1.21|1.18|1.19|1.1902|1700000000000|known|100|100",
    ]
    lines=[VERSION,nonce,"MetaQuotes-Demo","1234",str(NOW+5),"USD","100000","100025","2000","98025","6416",
           str(sum(x.startswith("P|") for x in rows)),str(sum(x.startswith("O|") for x in rows)),"demo",
           "1|1699920000|1700000000|3|1|1|1|-2.5|10000",*rows,"END"]
    for k,v in patch.items():lines[int(k)]=v
    (env[0]/f"ICTSMC_native_risk_{nonce}.reply").write_text("\n".join(lines)+"\n",encoding="ascii")

def test_native_risk_snapshot_and_no_authority(env):
    n=start(env);reply(env,n)
    v=verify(env[0],n,now=NOW+10)
    assert v["positions"]==1 and v["pending_orders"]==1
    assert v["gross_entry_stop_loss"]==600 and v["gross_remaining_stop_loss"]==850
    assert v["gross_remaining_pct_equity"]==pytest.approx(850/100025*100)
    assert v["server_day_history"]["observed_trading_net"]==-2.5
    assert v["server_day_history"]["other_deals"]==1
    for key in ("order_authority","execution_authorized","broker_risk_ledger_reconciled",
                "official_baseline_verified","persistent_risk_reservation_created","quote_freshness_verified","cost_gap_coverage_complete"):
        assert v[key] is False
    assert "ticket" not in repr(v)
    with pytest.raises(ValueError,match="consumed"):
        verify(env[0],n,now=NOW+11)

def test_no_stop_never_zero_total_risk(env):
    n=start(env);reply(env,n,["P|1|XAUUSD|buy|0.5|3500|0|3600|3505|3505.2|1700000000000|missing_stop|0|0"])
    v=verify(env[0],n,now=NOW+10)
    assert v["missing_stop_count"]==1 and v["unknown_estimates"]==1
    assert v["gross_remaining_stop_loss"] is None and v["gross_remaining_pct_equity"] is None
    assert v["known_gross_remaining_stop_loss"]==0 and not v["order_authority"]

def test_account_flat_and_history_unavailable(env):
    n=start(env);reply(env,n,[],**{"14":"0|0|0|0|0|0|0|0|0"})
    v=verify(env[0],n,now=NOW+10)
    assert v["gross_remaining_stop_loss"]==0 and not v["server_day_history"]["available"]
    assert not v["broker_risk_ledger_reconciled"] and not v["official_baseline_verified"]

@pytest.mark.parametrize("changes",[{"1":"a"*32},{"3":"5678"},{"4":str(NOW+100)},{"7":"NaN"},{"11":"8"},{"13":"real"},{"14":"1|0|0|3|1|1|1|0|0"}])
def test_bad_scope_or_history_rejected(env,changes):
    n=start(env);reply(env,n,**changes)
    with pytest.raises(ValueError):verify(env[0],n,now=NOW+10)

@pytest.mark.parametrize("row",[
    "P|1|XAUUSD|buy|0.5|3500|3510|3600|3505|3505.2|1700000000000|known|500|750",
    "P|1|XAUUSD|buy|0.5|3500|0|3600|3505|3505.2|1700000000000|known|500|750",
    "P|1|XAUUSD|buy|0.5|3500|3490|3600|3505|3505.2|1700000000000|missing_stop|500|0",
    "O|1|XAUUSD|sell|0.5|3500|3510|3400|3505|3505.2|1700000000000|known|100|101",
    "P|1|XAUUSD|unsupported|0.5|3500|3490|3600|3505|3505.2|1700000000000|known|100|100",
])
def test_inconsistent_risk_rows_rejected(env,row):
    n=start(env);reply(env,n,[row])
    with pytest.raises(ValueError):verify(env[0],n,now=NOW+10)

def test_duplicate_tickets_and_expiry(env):
    n=start(env);row="P|1|XAUUSD|buy|0.5|3500|3490|3600|3505|3505.2|1700000000000|known|500|750"
    reply(env,n,[row,row])
    with pytest.raises(ValueError,match="duplicate"):verify(env[0],n,now=NOW+10)
    with pytest.raises(ValueError,match="expired"):verify(env[0],n,now=NOW+1000)

def test_native_source_only_read_and_estimate(env):
    n=start(env)
    path=env[1]/"MQL5"/"Scripts"/SCRIPT
    src=path.read_text()
    assert "OrderCalcProfit(" in src and "HistorySelect(" in src
    assert "ACCOUNT_TRADE_MODE_DEMO" in src and "Inventory(keys2" in src
    for forbidden in ("OrderSend(","OrderCheck(","OrderSendAsync(","CTrade","WebRequest(","#import"):
        assert forbidden not in src
    path.write_text("existing unrelated")
    with pytest.raises(ValueError,match="refusing overwrite"):start(env)
