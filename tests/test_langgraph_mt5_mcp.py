import pytest

from ict_smc_quant.mt5_mcp import _read_only_allowlist
from ict_smc_quant.research_graph import validate_research_inputs


def test_mt5_allowlist_requires_explicit_read_only_tools():
    assert _read_only_allowlist("symbol_info,copy_ticks_range") == frozenset({"symbol_info", "copy_ticks_range"})
    with pytest.raises(ValueError):
        _read_only_allowlist("symbol_info,order_send")


def test_mt5_allowlist_empty_is_empty_not_wildcard():
    assert _read_only_allowlist("") == frozenset()


def test_research_graph_rejects_missing_provenance_and_spreads():
    result = validate_research_inputs({})
    assert result["decision"] == "rejected"
    assert "missing_dataset_hash" in result["reasons"]
    assert "historical_bid_ask_spread_incomplete" in result["reasons"]


def test_research_graph_accepts_only_complete_prerequisites():
    result = validate_research_inputs({
        "dataset_hash": "a" * 64,
        "point_in_time_valid": True,
        "spread_complete": True,
        "leakage_checks_passed": True,
    })
    assert result == {"decision": "research_ready", "reasons": []}
