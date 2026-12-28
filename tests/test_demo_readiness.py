from ict_smc_quant.demo_readiness import readiness

def test_healthy_demo_still_cannot_bypass_unimplemented_governor():
    d=readiness(snapshot={"broker_detection":{"account_mode":"demo","terminal_reported_trade_allowed":True,
        "terminal_reported_ea_allowed":True,"terminal_reported_connected":True}},latency={"state":"healthy"},
        credential_selected=True,persistent_diagnostics=True)
    assert d["checks"]["terminal_reports_demo"]
    assert not d["demo_order_routing_enabled"] and not d["live_execution_authorized"]
    assert "broker_risk_ledger_reconciled" in d["blockers"]

def test_real_unknown_and_stale_never_qualify():
    for mode in ("real","contest","unknown"):
        d=readiness(snapshot={"broker_detection":{"account_mode":mode}},latency={"state":"stale"},
                    credential_selected=True,persistent_diagnostics=False)
        assert "terminal_reports_demo" in d["blockers"]
        assert "fresh_broker_heartbeat" in d["blockers"]
        assert not d["demo_order_routing_enabled"]
