"""Optional MCP SDK discovery with explicit operator-owned destination approval.

An approval is an exact, immutable server configuration obtained independently
of untrusted model/tool output. Never build it from the requested configuration
at the point of use. This is a credential boundary, not a subprocess sandbox.
"""
from contextlib import AsyncExitStack, asynccontextmanager
from dataclasses import dataclass
from importlib.metadata import version
import os
from pathlib import Path
from urllib.parse import urlsplit
from .secret_broker import (FINANCIAL_DATASETS_ADAPTER, FINANCIAL_DATASETS_ENV,
                            FINANCIAL_DATASETS_PROVIDER)


@dataclass(frozen=True)
class MCPServer:
    name: str
    transport: str
    url: str = ""
    command: str = ""
    args: tuple[str, ...] = ()
    token_env: str = ""
    auth_header: str = "Authorization"

    def validate(self):
        fields = (self.name, self.transport, self.url, self.command,
                  self.token_env, self.auth_header)
        if not all(type(v) is str and not any(ord(c) < 32 or ord(c) == 127 for c in v)
                   for v in fields):
            raise ValueError("invalid server configuration fields")
        if type(self.args) is not tuple or not all(
            type(v) is str and "\x00" not in v for v in self.args
        ):
            raise ValueError("immutable command arguments required")
        if not self.name.strip():
            raise ValueError("server name required")
        if self.transport == "streamable_http":
            u = urlsplit(self.url)
            if (u.scheme != "https" or not u.hostname or u.username is not None
                    or u.password is not None or u.fragment or u.query
                    or any(c.isspace() for c in self.url) or "\\" in self.url
                    or "#" in self.url or "?" in self.url):
                raise ValueError("HTTPS endpoint without credentials, query or fragment required")
            # Access port to reject malformed numeric ports.
            _ = u.port
            if self.command or self.args:
                raise ValueError("mixed transport")
        elif self.transport == "stdio":
            if (not self.command or self.url or not Path(self.command).is_absolute()
                    or self.command.startswith(("//", "\\\\"))):
                raise ValueError("absolute local command required")
            if self.token_env and not self.token_env.upper().endswith(
                ("TOKEN", "API_KEY", "SECRET", "PASSWORD")
            ):
                raise ValueError("stdio secret reference must not reconfigure the process environment")
        else:
            raise ValueError("unsupported transport")
        if self.auth_header not in ("Authorization", "X-API-KEY"):
            raise ValueError("unsupported auth header")
        if self.auth_header == "X-API-KEY" and self.url != "https://mcp.financialdatasets.ai/api":
            raise ValueError("API key destination not approved")
        if self.token_env and (not self.token_env.isascii() or not self.token_env.isidentifier()):
            raise ValueError("invalid secret reference")


FINANCIAL_DATASETS_SERVER = MCPServer(
    FINANCIAL_DATASETS_PROVIDER, "streamable_http",
    url="https://mcp.financialdatasets.ai/api", token_env=FINANCIAL_DATASETS_ENV,
    auth_header="X-API-KEY",
)


def _require_approval(config, approved, approved_server):
    # This check precedes imports, environment access and process/network activity.
    if approved is not True or type(approved_server) is not MCPServer:
        raise PermissionError("explicit, exact operator-owned server approval required")
    if type(config) is not MCPServer:
        raise PermissionError("invalid requested server configuration")
    config.validate()
    approved_server.validate()
    if config != approved_server:
        raise PermissionError("server configuration does not match approved destination")


def _http_library():
    # MCP 1.x uses httpx; MCP 2.x uses httpx2. Fail closed on unknown SDKs.
    major = version("mcp").split(".", 1)[0]
    if major == "1":
        import httpx
        return httpx
    if major == "2":
        import httpx2
        return httpx2
    raise RuntimeError("unreviewed MCP SDK transport version")


def _http_client(http, config, headers, **kwargs):
    approved_url = http.URL(config.url)

    async def same_destination(request):
        if request.url != approved_url:
            raise PermissionError("MCP request destination changed")

    async def no_redirect(response):
        # Recent SDK versions can follow same-origin redirects themselves,
        # regardless of the HTTP client's follow_redirects setting.
        if 300 <= response.status_code < 400:
            raise PermissionError("MCP redirect rejected; approve the final endpoint separately")

    return http.AsyncClient(
        headers=headers, follow_redirects=False, trust_env=False,
        timeout=http.Timeout(30.0, read=300.0),
        event_hooks={"request": [same_destination], "response": [no_redirect]},
        **kwargs,
    )


@asynccontextmanager
async def connect(config: MCPServer, *, approved=False, approved_server=None, provider_keys=None):
    _require_approval(config, approved, approved_server)
    if provider_keys is not None and config != FINANCIAL_DATASETS_SERVER:
        raise PermissionError("Managed credential not bound to this destination")
    from mcp import ClientSession, StdioServerParameters

    async with AsyncExitStack() as stack:
        if config.transport == "stdio":
            from mcp.client.stdio import stdio_client
            env = {k: os.environ[k] for k in
                   ("PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "HOME") if k in os.environ}
            if config.token_env:
                env[config.token_env] = os.environ[config.token_env]
            streams = await stack.enter_async_context(stdio_client(StdioServerParameters(
                command=config.command, args=list(config.args), env=env
            )))
        else:
            # Require the SDK API accepting our guarded HTTP client. An older
            # incompatible SDK fails before any secret is looked up.
            from mcp.client.streamable_http import streamable_http_client
            http = _http_library()
            headers = {}
            if config.token_env:
                value = (provider_keys.resolve(
                    trusted_adapter=FINANCIAL_DATASETS_ADAPTER,
                    provider=FINANCIAL_DATASETS_PROVIDER, scope="market_data",
                ) if provider_keys is not None else os.environ[config.token_env])
                headers[config.auth_header] = (
                    ("Bearer " if config.auth_header == "Authorization" else "") + value
                )
            client = await stack.enter_async_context(_http_client(http, config, headers))
            streams = await stack.enter_async_context(
                streamable_http_client(config.url, http_client=client)
            )
        session = await stack.enter_async_context(ClientSession(streams[0], streams[1]))
        await session.initialize()
        yield session


async def discover(config, *, approved=False, approved_server=None, provider_keys=None):
    async with connect(config, approved=approved, approved_server=approved_server,
                       provider_keys=provider_keys) as session:
        from mcp.types import PaginatedRequestParams
        tools = []
        cursor = None
        seen = set()
        for _ in range(20):
            # The current 1.x and 2.x SDKs both support params and wire aliases.
            page = await session.list_tools(
                params=PaginatedRequestParams(cursor=cursor) if cursor else None
            )
            wire = page.model_dump(by_alias=True)
            tools.extend(dict(name=t["name"], input_schema=t["inputSchema"])
                         for t in wire["tools"])
            cursor = wire.get("nextCursor")
            if not cursor:
                return dict(server=config.name, tools=tools, execution_authorized=False)
            if cursor in seen:
                raise ValueError("repeated cursor")
            seen.add(cursor)
        raise ValueError("discovery page limit exceeded")


async def discover_financial_datasets(provider_keys, *, approved=False):
    """Known provider's read-only discovery, only after operator approval."""
    return await discover(FINANCIAL_DATASETS_SERVER, approved=approved,
                          approved_server=FINANCIAL_DATASETS_SERVER,
                          provider_keys=provider_keys)
