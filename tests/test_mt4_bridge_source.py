from pathlib import Path

def test_mt4_bridge_contains_no_trade_operations():
    source = (Path(__file__).parents[1] / "mt4" / "ICTSMC_ReadOnlyBridge.mq4").read_text()
    forbidden = ("OrderSend(", "OrderClose(", "OrderModify(", "OrderDelete(",
                 "OrderCloseBy(", "OrderSendAsync(")
    assert all(token not in source for token in forbidden)
    assert "IsDemo()" in source
    assert "WebRequest(" in source
    assert "bridge_rtt_ms" in source
    assert "terminal_ping_ms" in source
