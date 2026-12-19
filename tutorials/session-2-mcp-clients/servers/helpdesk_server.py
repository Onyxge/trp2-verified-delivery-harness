"""Help Desk MCP server (mock).

Tools:
  helpdesk_get_ticket  (read)   a ticket: customer, order, dates and the customer's text
  helpdesk_reply       (write)  send a reply to the customer; needs an idempotency key
  helpdesk_set_status  (write)  set a ticket's status; needs an idempotency key

Error codes: service_unavailable (temporary); not_found, invalid_argument, forbidden (permanent).

Run: uv run python -m servers.helpdesk_server  (port from HELPDESK_PORT, default 8101)
"""

from __future__ import annotations

import os
from typing import Annotated, Literal

from mcp.server.fastmcp import Context
from mcp.types import CallToolResult
from pydantic import Field

from servers.common import MockServer, fail, ok
from servers.seed import TICKETS

server = MockServer(
    "helpdesk",
    instructions="Customer support tickets for Halden Trail.",
    token_env={"HELPDESK_TOKEN_READ": "read", "HELPDESK_TOKEN_WRITE": "write"},
    seed={"tickets": TICKETS, "replies": [], "idempotency": {}},
)
mcp = server.mcp

Status = Literal["open", "waiting_on_customer", "with_person", "solved"]


def _replay(key: str, request: dict) -> CallToolResult | None:
    """Return the first result for a repeated idempotency key, or None if the key is new."""
    seen = server.data["idempotency"].get(key)
    if seen is None:
        return None
    if seen["request"] != request:
        return fail("idempotency_key_reused", "this key was already used for a different request")
    return ok({**seen["result"], "idempotent_replay": True})


@mcp.tool()
async def helpdesk_get_ticket(
    ticket_id: Annotated[str, Field(description="Ticket id, for example E1")],
) -> CallToolResult:
    """Get one ticket: customer, order and line, the date it was opened, and the customer's text."""
    if await server.planned_fault("helpdesk_get_ticket") == "unavailable":
        return fail("service_unavailable", "the help desk is temporarily unavailable")
    ticket = server.data["tickets"].get(ticket_id)
    if ticket is None:
        return fail("not_found", f"no ticket {ticket_id}")
    return ok(ticket)


@mcp.tool()
async def helpdesk_reply(
    ticket_id: Annotated[str, Field(description="Ticket id, for example E1")],
    text: Annotated[str, Field(description="Reply shown to the customer")],
    idempotency_key: Annotated[str, Field(description="Same key on every retry of the same reply")],
    ctx: Context,
) -> CallToolResult:
    """Send a reply to the customer on a ticket. Needs a write token."""
    if server.scope_of(ctx) != "write":
        return fail("forbidden", "this token can only read; helpdesk_reply needs a write token")
    if await server.planned_fault("helpdesk_reply") == "unavailable":
        return fail("service_unavailable", "the help desk is temporarily unavailable")
    request = {"ticket_id": ticket_id, "text": text}
    if (replayed := _replay(idempotency_key, request)) is not None:
        return replayed
    if ticket_id not in server.data["tickets"]:
        return fail("not_found", f"no ticket {ticket_id}")
    reply = {"reply_id": f"rp_{len(server.data['replies']) + 1:04d}", **request}
    server.data["replies"].append(reply)
    server.data["idempotency"][idempotency_key] = {"request": request, "result": reply}
    return ok(reply)


@mcp.tool()
async def helpdesk_set_status(
    ticket_id: Annotated[str, Field(description="Ticket id, for example E1")],
    status: Annotated[Status, Field(description="New status")],
    note: Annotated[str, Field(description="Internal note for the support team")],
    idempotency_key: Annotated[str, Field(description="Same key on every retry of the same change")],
    ctx: Context,
) -> CallToolResult:
    """Set a ticket's status. with_person hands it to the support team. Needs a write token."""
    if server.scope_of(ctx) != "write":
        return fail("forbidden", "this token can only read; helpdesk_set_status needs a write token")
    request = {"ticket_id": ticket_id, "status": status, "note": note}
    if (replayed := _replay(idempotency_key, request)) is not None:
        return replayed
    ticket = server.data["tickets"].get(ticket_id)
    if ticket is None:
        return fail("not_found", f"no ticket {ticket_id}")
    ticket["status"] = status
    result = {"ticket_id": ticket_id, "status": status, "note": note}
    server.data["idempotency"][idempotency_key] = {"request": request, "result": result}
    return ok(result)


if __name__ == "__main__":
    server.run(int(os.environ.get("HELPDESK_PORT", "8101")))
