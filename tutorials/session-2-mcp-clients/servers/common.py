"""Pieces shared by the three mock MCP servers.

- Bearer-token auth with two scopes, "read" and "write". An unknown token gets HTTP 401.
- A structured error envelope for failed tool calls:
      isError: true, structuredContent: {"error": {"code": ..., "message": ...}}
- Fault injection: POST /_faults makes the next call(s) to one tool fail on purpose.
- POST /_reset puts the seed data back. GET /_health says the server is up.

These are mock servers for teaching. They bind to 127.0.0.1 only and hold no real data.
"""

from __future__ import annotations

import asyncio
import copy
import json
import os
import sys
from collections import defaultdict, deque
from typing import Any

import uvicorn
from dotenv import load_dotenv
from mcp.server.fastmcp import Context, FastMCP
from mcp.types import CallToolResult, TextContent
from starlette.requests import Request
from starlette.responses import JSONResponse

FAULT_MODES = {
    "unavailable",    # fail at once with service_unavailable; nothing happens
    "timeout",        # answer slower than the client's per-call timeout; the work still happens
    "drop_response",  # do the work, then fail with service_unavailable: the reply is lost
}
SLOW_SECONDS = 8.0  # longer than the client's per-call timeout (3 s by default)


def ok(data: dict[str, Any]) -> CallToolResult:
    """A successful tool result: readable text in `content`, data in `structuredContent`."""
    return CallToolResult(
        content=[TextContent(type="text", text=json.dumps(data, indent=2))],
        structuredContent=data,
        isError=False,
    )


def fail(code: str, message: str) -> CallToolResult:
    """A failed tool result. The code says what went wrong; the docs say which codes are temporary."""
    error = {"error": {"code": code, "message": message}}
    return CallToolResult(
        content=[TextContent(type="text", text=f"{code}: {message}")],
        structuredContent=error,
        isError=True,
    )


class Faults:
    """A queue of planned failures per tool, set through POST /_faults."""

    def __init__(self) -> None:
        self._planned: dict[str, deque[str]] = defaultdict(deque)

    def add(self, tool: str, mode: str, count: int) -> None:
        self._planned[tool].extend([mode] * count)

    def take(self, tool: str) -> str | None:
        queue = self._planned.get(tool)
        return queue.popleft() if queue else None

    def clear(self) -> None:
        self._planned.clear()


class BearerAuth:
    """ASGI middleware: every request to /mcp needs a known bearer token."""

    def __init__(self, app, tokens: dict[str, str]) -> None:
        self.app = app
        self.tokens = tokens

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] == "http" and scope["path"].startswith("/mcp"):
            headers = dict(scope["headers"])
            auth = headers.get(b"authorization", b"").decode()
            token = auth.removeprefix("Bearer ").strip()
            if token not in self.tokens:
                response = JSONResponse({"error": "unknown or missing bearer token"}, status_code=401)
                await response(scope, receive, send)
                return
        await self.app(scope, receive, send)


class MockServer:
    """One mock service: a FastMCP server plus auth, seed data, faults and admin routes."""

    def __init__(self, name: str, instructions: str, token_env: dict[str, str], seed: dict) -> None:
        load_dotenv()
        self.tokens = {os.environ.get(env, ""): scope for env, scope in token_env.items()}
        self.tokens.pop("", None)
        if not self.tokens:
            sys.exit(f"{name}: no tokens configured. Run ./demo.sh setup first.")
        self.seed = seed
        self.data = copy.deepcopy(seed)
        self.faults = Faults()
        self.mcp = FastMCP(name, instructions=instructions, stateless_http=True, json_response=True)
        self._add_admin_routes()

    # --- used by the tools ---------------------------------------------------------------

    def scope_of(self, ctx: Context) -> str | None:
        """The scope ("read" or "write") of the token on this request."""
        request = ctx.request_context.request
        auth = request.headers.get("authorization", "") if request else ""
        return self.tokens.get(auth.removeprefix("Bearer ").strip())

    async def planned_fault(self, tool: str) -> str | None:
        """Take the next planned fault for this tool. A timeout fault sleeps here."""
        mode = self.faults.take(tool)
        if mode == "timeout":
            await asyncio.sleep(SLOW_SECONDS)
        return mode

    # --- admin routes (local only) -------------------------------------------------------

    def _add_admin_routes(self) -> None:
        @self.mcp.custom_route("/_health", methods=["GET"])
        async def health(request: Request) -> JSONResponse:
            return JSONResponse({"ok": True, "server": self.mcp.name})

        @self.mcp.custom_route("/_reset", methods=["POST"])
        async def reset(request: Request) -> JSONResponse:
            self.data = copy.deepcopy(self.seed)
            self.faults.clear()
            return JSONResponse({"ok": True, "reset": self.mcp.name})

        @self.mcp.custom_route("/_faults", methods=["POST"])
        async def add_fault(request: Request) -> JSONResponse:
            body = await request.json()
            tool, mode, count = body.get("tool"), body.get("mode"), int(body.get("count", 1))
            if mode not in FAULT_MODES:
                return JSONResponse({"error": f"mode must be one of {sorted(FAULT_MODES)}"}, status_code=400)
            self.faults.add(tool, mode, count)
            return JSONResponse({"ok": True, "planned": {"tool": tool, "mode": mode, "count": count}})

    # --- running -------------------------------------------------------------------------

    def asgi_app(self):
        return BearerAuth(self.mcp.streamable_http_app(), self.tokens)

    def run(self, port: int) -> None:
        print(f"{self.mcp.name} listening on http://127.0.0.1:{port}/mcp", flush=True)
        uvicorn.run(self.asgi_app(), host="127.0.0.1", port=port, log_level="warning")
