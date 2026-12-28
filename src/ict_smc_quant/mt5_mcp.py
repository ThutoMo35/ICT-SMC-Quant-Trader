"""Read-only MT5 MCP discovery for LangChain."""
from __future__ import annotations
from contextlib import asynccontextmanager
import os
from typing import AsyncIterator, Sequence

# Explicit known data-only operations; new vendor tools are denied by default.
_READ_ONLY_NAMES = frozenset({
    "symbol_info", "copy_ticks_range", "copy_rates_range", "account_info",
    "positions_get", "orders_get", "history_deals_get", "history_orders_get",
    "get_trading_account_info", "get_trading_open_positions",
    "get_trading_history_orders", "get_trading_history_positions",
    "get_marketwatch_symbols", "get_chart_history", "get_chart_ticks_history",
    "get_time_information",
})

def _validate_read_only(names: frozenset[str]) -> frozenset[str]:
    if names - _READ_ONLY_NAMES:
        raise ValueError("Unrecognized or state-changing MT5 MCP tools cannot be allowlisted")
    return names

def _read_only_allowlist(value: str | None = None) -> frozenset[str]:
    raw = os.getenv("ICT_SMC_MT5_MCP_READ_ONLY_TOOLS", "") if value is None else value
    return _validate_read_only(frozenset(part.strip() for part in raw.split(",") if part.strip()))

@asynccontextmanager
async def mt5_read_only_tools(endpoint: str | None = None, *, allowlist: Sequence[str] | None = None) -> AsyncIterator[list[object]]:
    """Yield exact allowlisted tools while the MCP session remains open.

    Set ICT_SMC_MT5_MCP_URL and ICT_SMC_MT5_MCP_READ_ONLY_TOOLS.
    The server must independently enforce read-only permissions.
    """
    url = endpoint or os.getenv("ICT_SMC_MT5_MCP_URL")
    if not url:
        raise RuntimeError("Set ICT_SMC_MT5_MCP_URL to the MT5 MCP endpoint")
    permitted = frozenset(allowlist) if allowlist is not None else _read_only_allowlist()
    if not permitted:
        raise RuntimeError("No read-only MT5 MCP tools allowlisted; refusing broad tool exposure")
    _validate_read_only(permitted)
    try:
        from langchain.mcp import MCPAdapter
    except ImportError as exc:
        raise RuntimeError('Install the "orchestration" extra to enable LangChain MCP support') from exc
    async with MCPAdapter(url) as adapter:
        discovered = await adapter.list_tools()
        by_name = {tool.name: tool for tool in discovered}
        missing = sorted(permitted - set(by_name))
        if missing:
            raise RuntimeError(f"Configured MT5 MCP tools were not found: {missing}")
        selected = [by_name[name] for name in sorted(permitted)]
        _validate_read_only(frozenset(tool.name for tool in selected))
        yield selected


def diagnose_native_mcp(*, port: int = 22346, api_key: str) -> dict:
    """Authenticated localhost-only native MCP initialize/list probe.

    No tools/call, no account data, no redirects/proxies, no credential persistence.
    A successful listing proves discovery only, never execution or account identity.
    """
    import http.client
    import json
    import re

    result = {"status": "mcp_unavailable", "http_status": None, "account_tool_advertised": False,
              "quote_tool_advertised": False, "order_authority": False,
              "guidance": "Check MT5 Tools > Options > MCP, loopback address and API key."}
    if type(port) is not int or not 1 <= port <= 65535 or not isinstance(api_key, str) or not re.fullmatch(r"[!-~]{1,4096}", api_key):
        result["status"] = "invalid_local_configuration"
        return result

    headers = {"Authorization": "Bearer " + api_key, "Content-Type": "application/json",
               "Accept": "application/json, text/event-stream"}
    protocol = "2025-03-26"
    session = None

    def request(method, *, ident=None, params=None):
        payload = {"jsonrpc": "2.0", "method": method}
        if ident is not None:
            payload["id"] = ident
        if params is not None:
            payload["params"] = params
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=15)
        try:
            conn.request("POST", "/mcp", body=json.dumps(payload), headers=headers)
            response = conn.getresponse()
            result["http_status"] = response.status
            if response.status in {401, 403}:
                result["status"] = "mcp_auth_failed"
                raise ValueError
            if not 200 <= response.status < 300:
                raise ValueError
            if ident is None:
                return {}, response.getheader("Mcp-Session-Id")
            content_type = (response.getheader("Content-Type") or "").split(";")[0].strip().lower()
            if content_type == "application/json":
                raw = response.read(262145)
                if len(raw) > 262144:
                    raise ValueError
                obj = json.loads(raw)
            elif content_type == "text/event-stream":
                size = 0
                data = []
                obj = None
                while size <= 262144:
                    line = response.readline(262145-size)
                    size += len(line)
                    if not line:
                        break
                    if line.startswith(b"data:"):
                        data.append(line[5:].strip())
                    elif not line.strip() and data:
                        obj = json.loads(b"\n".join(data))
                        data = []
                        if isinstance(obj, dict) and obj.get("id") == ident:
                            break
                if size > 262144:
                    raise ValueError
            else:
                raise ValueError
            if not isinstance(obj, dict) or obj.get("jsonrpc") != "2.0" or obj.get("id") != ident or not isinstance(obj.get("result"), dict):
                raise ValueError
            return obj["result"], response.getheader("Mcp-Session-Id")
        finally:
            conn.close()

    try:
        initialized, session = request("initialize", ident=1, params={
            "protocolVersion": protocol, "capabilities": {},
            "clientInfo": {"name": "ict-smc-diagnostics", "version": "1.0"}})
        protocol = initialized.get("protocolVersion")
        if protocol not in {"2025-03-26", "2025-06-18", "2025-11-25"}:
            raise ValueError
        headers["MCP-Protocol-Version"] = protocol
        if session is not None:
            if not re.fullmatch(r"[!-~]{1,4096}", session):
                raise ValueError
            headers["Mcp-Session-Id"] = session
        request("notifications/initialized")
        listed, _ = request("tools/list", ident=2)
        rows = listed.get("tools")
        if not isinstance(rows, list) or any(not isinstance(row, dict) or not isinstance(row.get("name"), str) for row in rows):
            raise ValueError
        names = {row["name"] for row in rows}
        result.update(status="mcp_discovery_ready", account_tool_advertised="get_trading_account_info" in names,
                      quote_tool_advertised=bool({"get_chart_history", "get_chart_ticks_history"} & names),
                      guidance="Authenticated discovery only; account identity, market data and all execution remain unverified.")
        if listed.get("nextCursor"):
            result["guidance"] += " First page only."
    except (OSError, ValueError, TypeError, http.client.HTTPException):
        pass
    finally:
        if session and "Mcp-Session-Id" in headers:
            # Close the diagnostic session without invoking any terminal tool.
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            try:
                conn.request("DELETE", "/mcp", headers=headers)
                conn.getresponse().close()
            except (OSError, http.client.HTTPException):
                pass
            finally:
                conn.close()
    return result
