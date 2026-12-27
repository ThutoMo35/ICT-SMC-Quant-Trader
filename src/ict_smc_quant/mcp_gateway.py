"""Optional MCP SDK integration. Discovery only; no arbitrary remote tool execution."""
from dataclasses import dataclass
from urllib.parse import urlsplit
import os
from contextlib import asynccontextmanager

@dataclass(frozen=True)
class MCPServer:
    name: str
    transport: str
    url: str = ""
    command: str = ""
    args: tuple[str,...] = ()
    token_env: str = ""
    auth_header: str = "Authorization"

    def validate(self):
        if not self.name.strip(): raise ValueError("server name required")
        if self.transport=="streamable_http":
            u=urlsplit(self.url)
            if u.scheme!="https" or not u.hostname or u.username or u.password or u.fragment:
                raise ValueError("HTTPS endpoint without embedded credentials required")
            if self.command or self.args: raise ValueError("mixed transport")
        elif self.transport=="stdio":
            if not self.command or self.url: raise ValueError("invalid local command")
        else: raise ValueError("unsupported transport")
        if self.auth_header not in ("Authorization","X-API-KEY"):
            raise ValueError("unsupported auth header")
        if self.auth_header=="X-API-KEY" and self.url!="https://mcp.financialdatasets.ai/api":
            raise ValueError("API key destination not approved")
        if self.token_env and not self.token_env.isidentifier():
            raise ValueError("invalid secret reference")

@asynccontextmanager
async def connect(config: MCPServer, *, approved=False):
    config.validate()
    if approved is not True: raise PermissionError("explicit server approval required")
    from mcp import ClientSession, StdioServerParameters
    if config.transport=="stdio":
        from mcp.client.stdio import stdio_client
        env={k:os.environ[k] for k in ("PATH","SYSTEMROOT","WINDIR","TEMP","TMP","HOME") if k in os.environ}
        if config.token_env: env[config.token_env]=os.environ[config.token_env]
        transport=stdio_client(StdioServerParameters(command=config.command,args=list(config.args),env=env))
    else:
        from mcp.client.streamable_http import streamablehttp_client
        headers={config.auth_header: ("Bearer " if config.auth_header=="Authorization" else "")+os.environ[config.token_env]} if config.token_env else {}
        transport=streamablehttp_client(config.url,headers=headers)
    async with transport as streams:
        async with ClientSession(streams[0],streams[1]) as session:
            await session.initialize()
            yield session

async def discover(config, *, approved=False):
    async with connect(config,approved=approved) as session:
        tools=[]
        cursor=None
        seen=set()
        for _ in range(20):
            page=await session.list_tools(cursor=cursor)
            tools.extend(dict(name=t.name,input_schema=t.inputSchema) for t in page.tools)
            cursor=page.nextCursor
            if not cursor: return dict(server=config.name,tools=tools,execution_authorized=False)
            if cursor in seen: raise ValueError("repeated cursor")
            seen.add(cursor)
        raise ValueError("discovery page limit exceeded")
