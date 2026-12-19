"""A small MCP client for the support app: connect, list tools, call a tool, retry safely.

The four rules this file teaches:
1. Read the result: structuredContent for data, isError for a failed tool call.
2. isError alone doesn't say whether to retry. Decide from the error code and the
   service's documented behaviour (TRANSIENT_CODES below).
3. Every call has a timeout, and all attempts together stay inside the caller's deadline.
4. A retry of a side effect sends the same arguments, including the same idempotency key.
"""

from __future__ import annotations

import asyncio
import json
import random
import time
from contextlib import asynccontextmanager
from datetime import timedelta
from typing import Any, AsyncIterator, Callable

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from mcp.shared.exceptions import McpError
from mcp.types import CallToolResult

from support_app.config import redact

# From the services' documentation: these error codes are temporary, so a retry may succeed.
# Every other code is permanent: fix the request or hand the case to a person.
TRANSIENT_CODES = {"service_unavailable", "rate_limited", "timeout"}

Log = Callable[[str], None]


class ToolCallFailed(Exception):
    """A tool call that came back with isError, or timed out."""

    def __init__(self, tool: str, code: str, message: str) -> None:
        super().__init__(f"{tool}: {code}: {message}")
        self.tool, self.code, self.message = tool, code, message

    @property
    def transient(self) -> bool:
        return self.code in TRANSIENT_CODES


class Deadline:
    """The caller's deadline for the whole job, for example 120 s per delivery."""

    def __init__(self, seconds: float) -> None:
        self.ends_at = time.monotonic() + seconds

    def remaining(self) -> float:
        return max(0.0, self.ends_at - time.monotonic())


class Service:
    """One connected MCP server."""

    def __init__(self, name: str, session: ClientSession, call_timeout_s: float, log: Log) -> None:
        self.name, self.session, self.call_timeout_s, self.log = name, session, call_timeout_s, log

    async def list_tools(self):
        return (await self.session.list_tools()).tools

    async def call_raw(self, tool: str, args: dict[str, Any], timeout_s: float | None = None) -> CallToolResult:
        """One tools/call with a timeout. Returns the result as it came back."""
        try:
            return await self.session.call_tool(
                tool, args, read_timeout_seconds=timedelta(seconds=timeout_s or self.call_timeout_s)
            )
        except McpError as exc:
            if exc.error.code == 408:  # the SDK's request timeout
                raise ToolCallFailed(tool, "timeout", f"no answer within {timeout_s or self.call_timeout_s:.0f} s") from exc
            raise  # a protocol error: a bug in our request, not something to retry

    async def call(self, tool: str, args: dict[str, Any], timeout_s: float | None = None) -> dict[str, Any]:
        """One call; returns structuredContent, or raises ToolCallFailed if the tool reported an error."""
        result = await self.call_raw(tool, args, timeout_s)
        data = result.structuredContent
        if data is None:  # a server that only sends text: parse it if it's JSON
            text = result.content[0].text if result.content else ""
            data = json.loads(text) if text.startswith("{") else {"text": text}
        if result.isError:
            error = data.get("error") or {"code": "unknown", "message": json.dumps(data)}
            raise ToolCallFailed(tool, error.get("code", "unknown"), error.get("message", ""))
        return data


@asynccontextmanager
async def connect(name: str, url: str, token: str, call_timeout_s: float, log: Log = print) -> AsyncIterator[Service]:
    """Open an MCP session: Streamable HTTP, bearer token, initialize."""
    log(f"connect  {name:<9} {url}  token={redact(token)}")
    # The bearer token travels on the HTTP client. (Older examples write this as
    # streamablehttp_client(url, headers={...}); that spelling is deprecated since mcp 1.2x.)
    http = httpx.AsyncClient(headers={"Authorization": f"Bearer {token}"}, timeout=httpx.Timeout(30, read=300))
    try:
        async with http, streamable_http_client(url, http_client=http) as (read, write, _):
            async with ClientSession(read, write) as session:
                await session.initialize()
                yield Service(name, session, call_timeout_s, log)
    except BaseExceptionGroup as group:  # the SDK's task groups wrap errors; show the real one
        error = _innermost(group)
        if isinstance(error, httpx.HTTPStatusError):
            raise ConnectionError(f"{name}: HTTP {error.response.status_code} from {url}") from None
        raise error from None


def _innermost(error: BaseException) -> BaseException:
    while isinstance(error, BaseExceptionGroup) and len(error.exceptions) == 1:
        error = error.exceptions[0]
    return error


async def call_with_retry(
    service: Service,
    tool: str,
    args: dict[str, Any],
    *,
    deadline: Deadline,
    max_attempts: int = 4,
    base_delay_s: float = 0.5,
    max_delay_s: float = 4.0,
    log: Log = print,
) -> dict[str, Any]:
    """Call a tool; retry only temporary failures, with capped exponential backoff and jitter.

    The arguments, including any idempotency key, are the same on every attempt.
    """
    for attempt in range(1, max_attempts + 1):
        timeout_s = min(service.call_timeout_s, deadline.remaining())
        try:
            data = await service.call(tool, args, timeout_s=timeout_s)
            log(f"  attempt {attempt}: {tool} → ok")
            return data
        except ToolCallFailed as failure:
            if not failure.transient:
                log(f"  attempt {attempt}: {tool} → {failure.code} (permanent: not retrying)")
                raise
            if attempt == max_attempts:
                log(f"  attempt {attempt}: {tool} → {failure.code} (temporary, but out of attempts)")
                raise
            # Full jitter: wait a random time up to the capped exponential step.
            delay = random.uniform(0, min(max_delay_s, base_delay_s * 2 ** (attempt - 1)))
            if delay >= deadline.remaining():
                log(f"  attempt {attempt}: {tool} → {failure.code} (no time left before the deadline)")
                raise
            log(f"  attempt {attempt}: {tool} → {failure.code} (temporary) · waiting {delay:.2f} s")
            await asyncio.sleep(delay)
    raise AssertionError("unreachable")
