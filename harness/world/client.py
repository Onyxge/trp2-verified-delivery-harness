"""A small MCP client for the world (world.mcp_url), written out so every step is visible.

    WorldClient(url, token)       one token: factory_token (brief, people, practice copy)
                                  or app_token (live services, used by deployed apps)
    await w.call("view")          -> the tool's structured result (dict) or its text
    await w.tools()               -> the tool list with input schemas

Protocol: JSON-RPC 2.0 over Streamable HTTP. We send initialize once, keep the
Mcp-Session-Id if the server gives one, and accept either a JSON body or an SSE stream.
503s and network errors are retried with backoff (the scenario has a 503 outage).
Anything that changes the world must carry an idempotency_key, so a retry is safe.
"""

from __future__ import annotations

import asyncio
import itertools
import json
import logging
from typing import Any

import httpx

log = logging.getLogger("harness.world")

PROTOCOL_VERSION = "2025-06-18"
RETRY_STATUSES = {429, 502, 503, 504}


class WorldError(Exception):
    """The world answered with an error we should not retry."""


class WorldClient:
    def __init__(self, url: str, token: str, *, timeout: float = 30.0, retries: int = 4):
        self.url = url
        self._headers = {
            "authorization": f"Bearer {token}",
            "content-type": "application/json",
            "accept": "application/json, text/event-stream",
        }
        self._http = httpx.AsyncClient(timeout=timeout)
        self._ids = itertools.count(1)
        self._session: str | None = None
        self._ready = False
        self._lock = asyncio.Lock()
        self.retries = retries

    async def close(self) -> None:
        await self._http.aclose()

    async def __aenter__(self) -> "WorldClient":
        return self

    async def __aexit__(self, *exc) -> None:
        await self.close()

    # ---- public -----------------------------------------------------------------
    async def tools(self) -> list[dict[str, Any]]:
        await self._initialize()
        return (await self._request("tools/list", {}))["tools"]

    async def call(self, name: str, arguments: dict[str, Any] | None = None) -> Any:
        """Call one world tool. Returns structuredContent if given, else parsed text."""
        await self._initialize()
        result = await self._request("tools/call", {"name": name, "arguments": arguments or {}})
        if result.get("isError"):
            raise WorldError(f"{name}: {_text(result)[:500]}")
        if result.get("structuredContent") is not None:
            return result["structuredContent"]
        text = _text(result)
        try:
            return json.loads(text)
        except (ValueError, TypeError):
            return text

    # ---- protocol ---------------------------------------------------------------
    async def _initialize(self) -> None:
        async with self._lock:
            if self._ready:
                return
            await self._request(
                "initialize",
                {
                    "protocolVersion": PROTOCOL_VERSION,
                    "capabilities": {},
                    "clientInfo": {"name": "verified-delivery-harness", "version": "0.1.0"},
                },
            )
            await self._post({"jsonrpc": "2.0", "method": "notifications/initialized"})
            self._ready = True

    async def _request(self, method: str, params: dict[str, Any]) -> dict[str, Any]:
        msg_id = next(self._ids)
        reply = await self._post({"jsonrpc": "2.0", "id": msg_id, "method": method, "params": params})
        if reply is None:
            raise WorldError(f"{method}: empty reply")
        if "error" in reply:
            raise WorldError(f"{method}: {reply['error']}")
        return reply["result"]

    async def _post(self, message: dict[str, Any]) -> dict[str, Any] | None:
        headers = dict(self._headers)
        if self._session:
            headers["mcp-session-id"] = self._session
        delay = 1.0
        for attempt in range(self.retries + 1):
            try:
                response = await self._http.post(self.url, content=json.dumps(message), headers=headers)
            except httpx.TransportError as exc:
                if attempt == self.retries:
                    raise WorldError(f"network: {exc}") from exc
                log.warning("world %s: %s; retry in %.0fs", message.get("method"), exc, delay)
            else:
                if response.status_code in RETRY_STATUSES and attempt < self.retries:
                    log.warning("world %s: HTTP %s; retry in %.0fs", message.get("method"), response.status_code, delay)
                else:
                    return self._read(response, message.get("id"))
            await asyncio.sleep(delay)
            delay = min(delay * 2, 8)
        raise AssertionError("unreachable")

    def _read(self, response: httpx.Response, msg_id: int | None) -> dict[str, Any] | None:
        if response.headers.get("mcp-session-id"):
            self._session = response.headers["mcp-session-id"]
        if response.status_code >= 400:
            raise WorldError(f"HTTP {response.status_code}: {response.text[:300]}")
        if msg_id is None or not response.content:
            return None
        if response.headers.get("content-type", "").startswith("text/event-stream"):
            for line in response.text.splitlines():
                if line.startswith("data:"):
                    data = json.loads(line[5:].strip())
                    if data.get("id") == msg_id:
                        return data
            return None
        return response.json()


def _text(result: dict[str, Any]) -> str:
    return "\n".join(part.get("text", "") for part in result.get("content", []) if part.get("type") == "text")
