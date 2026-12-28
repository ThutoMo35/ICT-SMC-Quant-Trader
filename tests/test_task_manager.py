from ict_smc_quant.task_manager import TaskManager
import pytest

def test_diagnostic_finishes():
    manager = TaskManager()
    job = manager.start("synthetic_execution")
    manager.close()
    result = manager.status()[0]
    assert result["id"] == job["id"]
    assert result["state"] == "completed", result
    assert result["result"]["synthetic"] is True
    assert len(result["result"]["trades"]) == 10
    with pytest.raises(ValueError):
        manager.start("synthetic_execution")

def test_reject_unknown_task():
    manager = TaskManager()
    try:
        with pytest.raises(ValueError):
            manager.start("live")
    finally:
        manager.close()


def test_bundled_scanner_replay_reports_aggregate_metrics():
    manager=TaskManager()
    job=manager.start('scanner_replay')
    manager.close()
    result=manager.status()[0]
    assert result['id']==job['id'] and result['state']=='completed', result
    agg=result['result']['aggregate_risk_metrics']['6']
    assert agg['trades']>100 and agg['calendar_days']>=30
    assert agg['sharpe_ratio'] is not None and agg['sortino_ratio'] is not None
    assert agg['calmar_ratio'] is not None and agg['execution_authorized'] is False
    assert agg['raw_kelly_fraction']<0 and agg['quarter_kelly_diagnostic']==0


def test_sniper_challenger_is_research_only_and_not_promoted():
    manager=TaskManager()
    job=manager.start('sniper_replay')
    manager.close()
    result=manager.status()[0]
    assert result['id']==job['id'] and result['state']=='completed',result
    data=result['result']
    assert data['research_only'] and not data['promotion_allowed'] and not data['execution_authorized']
    holdout=data['result']['later_evaluation']
    assert set(holdout['fvg_midpoint'])=={'0','6','12'}
    assert holdout['fvg_midpoint']['6']['net_bps']<0


def test_guarded_expectancy_abstains_on_unproven_edge():
    from ict_smc_quant.replay import run_bundled_guarded_expectancy_diagnostic
    result=run_bundled_guarded_expectancy_diagnostic()
    for cost in ('6','12'):
        study=result[cost]
        assert study['conflicting_signal_bars_rejected']>0
        assert study['aggregate']['trades']==0
        assert study['aggregate']['quarter_kelly_diagnostic']==0
        assert not study['promotion_allowed'] and not study['execution_authorized']


def test_top_down_strategy_node_task():
    manager=TaskManager();job=manager.start('top_down_analysis');manager.close()
    result=manager.status()[0]
    assert result['id']==job['id'] and result['state']=='completed',result
    assert not result['result']['execution_authorized'] and result['result']['research_only']


def test_daily_plan_task_has_session_windows_and_no_orders():
    manager=TaskManager();job=manager.start('daily_plan');manager.close();r=manager.status()[0]
    assert r['id']==job['id'] and r['state']=='completed'
    assert len(r['result']['watchlist'])==5 and len(r['result']['opening_windows'])==2
    assert r['result']['status']=='no_trade_plan' and not r['result']['execution_authorized']


def test_diagnostic_history_survives_restart(tmp_path):
    path=tmp_path/"diagnostics.sqlite3"
    a=TaskManager(path);job=a.start("synthetic_execution");a.close()
    b=TaskManager(path)
    try:
        restored=b.status()[0]
        assert restored["id"]==job["id"] and restored["state"]=="completed"
        assert restored["result"]["synthetic"]
    finally:b.close()
    assert b.history_path==path

def test_interrupted_receipt_cannot_restart_task(tmp_path):
    import sqlite3,json
    path=tmp_path/"diagnostics.sqlite3"
    a=TaskManager(path);a.close()
    with sqlite3.connect(path) as db:
        row={"id":"interrupted","kind":"synthetic_execution","state":"queued","created_at":"2026-01-01T00:00:00+00:00"}
        db.execute("INSERT INTO diagnostic_jobs VALUES(?,?,?)",(row["id"],row["created_at"],json.dumps(row)))
    b=TaskManager(path);b.close()
    assert b.status()[0]["state"]=="failed" and "restart" in b.status()[0]["error"]

def test_monte_carlo_task_is_repeatable_and_synthetic():
    from ict_smc_quant.workstation import synthetic_monte_carlo
    manager=TaskManager()
    job=manager.start("monte_carlo")
    manager.close()
    result=manager.status()[0]
    assert result["id"]==job["id"] and result["state"]=="completed"
    assert result["result"]==synthetic_monte_carlo()
    assert result["result"]["synthetic"] and not result["result"]["execution_authorized"]
    assert 0<=result["result"]["barrier_crossing_probability"]<=1

def test_historical_chart_valid_bounded_and_non_live():
    from ict_smc_quant.workstation import historical_chart
    chart=historical_chart()
    assert chart["live"] is False and chart["execution_authorized"] is False
    assert len(chart["bars"])==192 and chart["total_rows"]>len(chart["bars"])
    assert all(b["low"]<=b["open"]<=b["high"] and b["low"]<=b["close"]<=b["high"] for b in chart["bars"])
    assert len(chart["digest"])==64
    assert chart["bars"]==sorted(chart["bars"],key=lambda b:b["timestamp"])

def test_task_filters_keep_active_state_and_exclude_large_unrelated_results():
    m=TaskManager()
    j=m.start("synthetic_execution")
    m.close()
    assert m.status(summary=True)[0]["id"]==j["id"]
    assert "result" not in m.status(summary=True)[0]
    assert "result" not in m.status(kind="daily_plan")[0]
    assert m.status(kind="synthetic_execution")[0]["result"]["synthetic"]
    with pytest.raises(ValueError):
        m.status(kind="live")

def test_missing_mt5_data_provides_actionable_receipt(monkeypatch):
    monkeypatch.delenv("ICT_SMC_DATA_DIR", raising=False)
    m=TaskManager()
    m.start("historical_audit")
    m.close()
    assert m.status()[0]["error"]=="MT5 history data directory is not configured"
