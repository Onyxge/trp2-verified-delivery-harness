"""Demo steps 1-2: setup, discover the tools, call one, read the result, and meet the errors.

Run: uv run python -m support_app.discover
"""

from __future__ import annotations

import asyncio
import json

import httpx

from support_app.config import Settings, load, redact
from support_app.mcp_client import ToolCallFailed, connect


def heading(text: str) -> None:
    print(f"\n=== {text} ===")


def show_setup(s: Settings) -> None:
    heading("Setup: everything comes from configuration")
    print(f"help desk  {s.helpdesk_url}   read token {redact(s.helpdesk_token_read)}  write token {redact(s.helpdesk_token_write)}")
    print(f"payments   {s.payments_url}   read token {redact(s.payments_token_read)}  write token {redact(s.payments_token_write)}")
    print(f"per-call timeout {s.call_timeout_s:.0f} s · whole-job deadline {s.deadline_s:.0f} s")


async def show_tools(s: Settings) -> None:
    heading("1. Discover: initialize, then tools/list")
    for name, url, token in [("helpdesk", s.helpdesk_url, s.helpdesk_token_read), ("payments", s.payments_url, s.payments_token_read)]:
        async with connect(name, url, token, s.call_timeout_s) as service:
            for tool in await service.list_tools():
                required = tool.inputSchema.get("required", [])
                params = ", ".join(f"{p}*" if p in required else p for p in tool.inputSchema.get("properties", {}))
                print(f"  {tool.name}({params})")
                print(f"      {tool.description.splitlines()[0]}")
    print("  (* = required)")


async def show_call(s: Settings) -> None:
    heading("2. Call: tools/call helpdesk_get_ticket")
    request = {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
               "params": {"name": "helpdesk_get_ticket", "arguments": {"ticket_id": "E1"}}}
    print(f"→ {json.dumps(request)}")
    async with connect("helpdesk", s.helpdesk_url, s.helpdesk_token_read, s.call_timeout_s) as helpdesk:
        result = await helpdesk.call_raw("helpdesk_get_ticket", {"ticket_id": "E1"})
    print(f"← isError: {result.isError}")
    print("← content (text; here the same data as a JSON string, for clients that only read text):")
    print("    " + " ".join(result.content[0].text.split())[:110] + " …")
    print("← structuredContent (data, for code):")
    data = result.structuredContent
    print(f"    order_id={data['order_id']}  line_id={data['line_id']}  opened_on={data['opened_on']}")


async def show_errors(s: Settings) -> None:
    heading("3. Two kinds of failure")
    async with connect("payments", s.payments_url, s.payments_token_read, s.call_timeout_s) as payments:
        result = await payments.call_raw("payments_get_order", {"order_id": "HT-9999"})
    print("a) A tool error: the call worked, the tool reports a problem")
    print(f"   payments_get_order(HT-9999) → isError: {result.isError}  {json.dumps(result.structuredContent)}")

    print("b) A protocol error: the request itself is wrong, so there is no result at all")
    bad = {"jsonrpc": "2.0", "id": 2, "method": "tools/execute", "params": {}}
    response = httpx.post(
        s.payments_url,
        json=bad,
        headers={"Authorization": f"Bearer {s.payments_token_read}", "Accept": "application/json, text/event-stream"},
    )
    print(f"   → {json.dumps(bad)}")
    print(f"   ← {response.text}")
    print("   (Note: the spec lists an unknown tool name as a protocol error, but the Python SDK 1.x")
    print("    returns it as isError. Check what your server actually does.)")


async def show_scopes(s: Settings) -> None:
    heading("4. Tokens and access: a read token cannot move money")
    async with connect("payments", s.payments_url, s.payments_token_read, s.call_timeout_s) as payments:
        try:
            await payments.call("payments_refund", {"order_id": "HT-1001", "line_id": "L1", "amount": 17200,
                                                    "reason": "scope check", "idempotency_key": "scope-check"})
        except ToolCallFailed as failure:
            print(f"   payments_refund with the READ token → {failure.code}: {failure.message}")


async def main() -> None:
    s = load()
    show_setup(s)
    await show_tools(s)
    await show_call(s)
    await show_errors(s)
    await show_scopes(s)


if __name__ == "__main__":
    asyncio.run(main())
