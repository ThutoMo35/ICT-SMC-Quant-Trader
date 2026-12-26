"""Read-only MT5 MCP discovery for LangChain."""
from __future__ import annotations
from contextlib import asynccontextmanager
import os
from typing import AsyncIterator, Sequence

_FORBIDDEN_NAME_PARTS = ("order_send", "place_order", "submit_order", "modify_order", "close_position", "close_trade", "cancel_order", "delete_order", "execute_trade", "open_position", "trade_transaction")

def _read_only_allowlist(value: str | None = None) -> frozenset[str]:
    raw = os.getenv("ICT_SMC_MT5_MCP_READ_ONLY_TOOLS", "") if value is None else value
    names = frozenset(part.strip() for part in raw.split(",") if part.strip())
    unsafe = sorted(name for name in names if any(p in name.casefold() for p in _FORBIDDEN_NAME_PARTS))
    if unsafe:
        raise ValueError(f"State-changing MT5 MCP tools cannot be allowlisted: {unsafe}")
    return names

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
    unsafe = sorted(name for name in permitted if any(p in name.casefold() for p in _FORBIDDEN_NAME_PARTS))
    if unsafe:
        raise ValueError(f"State-changing MT5 MCP tools cannot be allowlisted: {unsafe}")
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
        if any(any(p in tool.name.casefold() for p in _FORBIDDEN_NAME_PARTS) for tool in selected):
            raise RuntimeError("Unsafe MT5 MCP tool detected; refusing connection")
        yield selected
