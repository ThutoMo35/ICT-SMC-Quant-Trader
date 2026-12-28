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
