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
