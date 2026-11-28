"""MCP client: discover and call tools on external MCP servers (stdio or streamable HTTP).

Servers come from the MCP_SERVERS env var, e.g.
  {"files": {"command": "uvx", "args": ["mcp-server-fetch"]},
   "docs":  {"url": "http://docs-mcp:8080/mcp"}}
Connections are opened per call (stateless, simple, robust to server restarts).
"""

from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from typing import Any

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.client.streamable_http import streamablehttp_client
from pydantic import BaseModel


class MCPServerConfig(BaseModel):
    command: str | None = None
    args: list[str] = []
    env: dict[str, str] | None = None
    url: str | None = None


SessionFactory = Callable[[str], AbstractAsyncContextManager[ClientSession]]


class MCPToolClient:
    def __init__(
        self, servers: dict[str, MCPServerConfig], session_factory: SessionFactory | None = None
    ):
        self.servers = servers
        self._factory = session_factory or self._default_session

    @asynccontextmanager
    async def _default_session(self, server: str) -> AsyncIterator[ClientSession]:
        cfg = self.servers[server]
        if cfg.url:
            async with streamablehttp_client(cfg.url) as (read, write, _):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    yield session
        elif cfg.command:
            params = StdioServerParameters(command=cfg.command, args=cfg.args, env=cfg.env)
            async with stdio_client(params) as (read, write):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    yield session
        else:
            raise ValueError(f"MCP server '{server}' needs a command or a url")

    async def list_tools(self) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for server in self.servers:
            async with self._factory(server) as session:
                res = await session.list_tools()
            out.extend(
                {
                    "server": server,
                    "name": t.name,
                    "description": t.description or "",
                    "input_schema": t.inputSchema,
                }
                for t in res.tools
            )
        return out

    async def call_tool(self, server: str, name: str, arguments: dict[str, Any]) -> str:
        if server not in self.servers:
            raise KeyError(f"Unknown MCP server: {server}")
        async with self._factory(server) as session:
            res = await session.call_tool(name, arguments)
        text = "\n".join(c.text for c in res.content if getattr(c, "type", "") == "text")
        if res.isError:
            raise RuntimeError(f"MCP tool '{name}' failed: {text}")
        return text
