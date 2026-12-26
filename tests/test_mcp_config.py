"""Offline project config checks. Never read credentials or contact services."""
import json
from pathlib import Path
import tomllib


def test_mcp_configuration():
    root = Path(__file__).resolve().parents[1]
    claude = json.loads((root / ".mcp.json").read_text(encoding="utf-8"))
    codex = tomllib.loads((root / ".codex/config.toml").read_text(encoding="utf-8"))
    expected = {
        "metaeditor": ("http://127.0.0.1:22345/mcp", "MT_LOCAL_MCP_TOKEN"),
        "terminal": ("http://127.0.0.1:22346/mcp", "MT_LOCAL_MCP_TOKEN"),
        "marketdata": ("https://www.metatrader.com/mcp", "MT_MARKETDATA_MCP_TOKEN"),
    }
    assert set(claude["mcpServers"]) == set(codex["mcp_servers"]) == set(expected)
    for name, (url, token) in expected.items():
        assert claude["mcpServers"][name] == {
            "type": "http", "url": url,
            "headers": {"Authorization": "Bearer ${" + token + "}"},
        }
        assert codex["mcp_servers"][name] == {
            "url": url, "enabled": True, "bearer_token_env_var": token,
            "default_tools_approval_mode": "prompt",
        }
