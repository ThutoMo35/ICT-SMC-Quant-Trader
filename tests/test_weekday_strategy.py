from datetime import datetime,timedelta,timezone
from ict_smc_quant.cross_strategy_inference import combine_signal_map
from ict_smc_quant.weekday_strategy import select_weekday,day_status

T=datetime(2026,12,28,tzinfo=timezone.utc)
S=[T+i*timedelta(minutes=15) for i in range(4)]

def test_combination_requires_nonconflicting_same_scope_recent_support():
    by={"bos_continuation":{S[1]:{1},S[2]:{1}},"crt":{S[0]:{1}},
        "validated_fvg":{S[2]:{-1}},"orb_london":{S[3]:{1}}}
    scope=[(0,"london",()),(0,"london",()),(0,"london",()),(0,"new_york",())]
    r=combine_signal_map(by,S,scope)
    assert r["combo_smc_crt"][S[1]]=={1}
    assert S[2] not in r["combo_smc_crt"]
    assert S[3] not in r["combo_smc_orb"]
    # Prior different sessions cannot support an anchor.
    by["bos_continuation"][S[3]]={1};by["crt"][S[2]]={1}
    assert S[3] not in combine_signal_map(by,S,scope)["combo_smc_crt"]


def metric(**kw):
    return dict(trades=40,active_entry_days=15,mean_log_account_proxy=.001,profit_factor=1.2,
                positive_active_entry_days=.55,sharpe_ratio=.5,max_closed_trade_drawdown=.08)|kw


def test_weekday_rank_unknown_vs_negative_and_no_holdout_selection():
    a={"weekday":0,"rule":"a","metrics":{"20":metric(mean_log_account_proxy=-.01)}}
    b={"weekday":1,"rule":"b","metrics":{"20":metric()},"holdout":-100}
    assert select_weekday([a,b])==b
    assert day_status(a["metrics"]["20"])=="negative_edge"
    assert day_status(metric(trades=39))=="insufficient_evidence"
    assert day_status(metric())=="development_candidate_unpromoted"


def test_day_gate_rejects_missing_and_wrong_venue():
    from ict_smc_quant.weekday_strategy import weekday_affinity
    assert weekday_affinity(None,None,instrument="BTCUSDT",venue="BINANCE_FUTURES_USDM",rule="crt",at=T)["status"]=="abstain"
    assert weekday_affinity({}, {},instrument="BTCUSDT",venue="SIM",rule="crt",at=T)["status"]=="abstain"


def test_day_gate_checks_locked_identity_and_recomputes_threshold():
    import json
    from hashlib import sha256
    from ict_smc_quant.weekday_strategy import weekday_affinity
    symbol="BTCUSDT";venue="BINANCE_FUTURES_USDM"
    cell={"rule":"crt","weekday":0,"metrics":{"20":metric()}}
    identity={"rule":"crt","weekday":0}
    d={"protocol":"weekday-strategy-v1","stage":"development","venue":venue,
       "period":["2022-07-01T00:00:00+00:00","2023-01-01T00:00:00+00:00"],
       "results":[{"symbol":symbol,"cells":[cell],"selected":identity}],"promotion_allowed":False}
    h={"protocol":"weekday-strategy-v1","stage":"holdout","venue":venue,
       "period":["2025-01-01T00:00:00+00:00","2025-07-01T00:00:00+00:00"],
       "discovery_sha256":sha256((json.dumps(d,separators=(",",":"))+"\n").encode()).hexdigest(),
       "results":[{"symbol":symbol,"selected":identity,"holdout_accessed":True,"holdout_pass":True,
       "metrics":{"20":metric()},"weekly_block_lower_mean_log_return":.01}],"promotion_allowed":False}
    args=dict(instrument=symbol,venue=venue,rule="crt",at=T)
    r=weekday_affinity(d,h,**args)
    assert r["status"]=="shadow_qualified" and not r["execution_authorized"]
    h["results"][0]["metrics"]["20"]["profit_factor"]=.9
    assert weekday_affinity(d,h,**args)["status"]=="abstain"
