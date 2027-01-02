"""Demo trading commissioning state; deliberately separate from paper diagnostics.

This is not a broker order authorization. Do not turn a simulator reservation
into a broker order without a broker-backed hard risk governor and reconciliation.
"""
def readiness(*, snapshot, latency, credential_selected, persistent_diagnostics, reconciliation=None, account_risk=None, order_check=None):
    detection=(snapshot or {}).get("broker_detection") or {}
    checks={
        "demo_account_selected": credential_selected is True,
        "terminal_reports_demo": detection.get("account_mode")=="demo",
        "fresh_broker_heartbeat": latency.get("state")=="healthy",
        "terminal_reports_trade_permission": detection.get("terminal_reported_trade_allowed") is True,
        "terminal_reports_expert_permission": detection.get("terminal_reported_ea_allowed") is True,
        "terminal_connected": detection.get("terminal_reported_connected") is True,
        "persistent_diagnostic_history": persistent_diagnostics is True,
        "fresh_read_only_broker_inventory": (reconciliation or {}).get("fresh") is True and latency.get("state")=="healthy",
        "fresh_read_only_account_risk_evidence": (account_risk or {}).get("fresh") is True and latency.get("state")=="healthy",
        "fresh_broker_order_check_passed": (order_check or {}).get("fresh") is True and (order_check or {}).get("status")=="check_passed" and latency.get("state")=="healthy",
        # The following are not implemented by existing simulation-only classes.
        "broker_risk_ledger_reconciled": False,
        "broker_order_lifecycle_verified": False,
        "independent_model_promotion_verified": False,
        "live_market_feed_and_calendar_verified": False,
    }
    return {"target_mode":"DEMO_TRADING","status":"blocked",
            "checks":checks,"blockers":[k for k,v in checks.items() if not v],
            "demo_order_routing_enabled":False,"live_execution_authorized":False,
            "paper_simulator_available":True, "order_check":order_check or {"status":"not_observed","fresh":False,"execution_authorized":False}, "reconciliation": reconciliation or {"status":"not_observed","fresh":False},
            "account_risk":account_risk or {"status":"not_observed","fresh":False,"execution_authorized":False}}
