"""Payments MCP server (mock).

Tools:
  payments_get_order     (read)   an order and its lines
  payments_list_refunds  (read)   every refund on an order: the ledger we show in the demo
  payments_refund        (write)  refund part of one order line; needs an idempotency key

Error codes (documented behaviour; the client decides retries from this table):
  service_unavailable     temporary  retry with backoff, same idempotency key
  not_found               permanent  the order or line does not exist
  invalid_argument        permanent  e.g. amount <= 0
  exceeds_paid            permanent  amount is more than was paid for the line
  idempotency_key_reused  permanent  same key sent with different arguments
  forbidden               permanent  the token's scope does not allow this tool

Run: uv run python -m servers.payments_server  (port from PAYMENTS_PORT, default 8102)
"""

from __future__ import annotations

import os
from typing import Annotated

from mcp.server.fastmcp import Context
from mcp.types import CallToolResult
from pydantic import Field

from servers.common import MockServer, fail, ok
from servers.seed import ORDERS

server = MockServer(
    "payments",
    instructions="Payments for Halden Trail orders. Amounts are in cents.",
    token_env={"PAYMENTS_TOKEN_READ": "read", "PAYMENTS_TOKEN_WRITE": "write"},
    seed={"orders": ORDERS, "refunds": [], "idempotency": {}},
)
mcp = server.mcp


@mcp.tool()
async def payments_get_order(
    order_id: Annotated[str, Field(description="Order id, for example HT-1001")],
) -> CallToolResult:
    """Get one order: delivery date, currency and its lines with the price paid (in cents)."""
    if await server.planned_fault("payments_get_order") == "unavailable":
        return fail("service_unavailable", "payments is temporarily unavailable")
    order = server.data["orders"].get(order_id)
    if order is None:
        return fail("not_found", f"no order {order_id}")
    return ok(order)


@mcp.tool()
async def payments_list_refunds(
    order_id: Annotated[str, Field(description="Order id, for example HT-1001")],
) -> CallToolResult:
    """List every refund made on an order, oldest first."""
    refunds = [r for r in server.data["refunds"] if r["order_id"] == order_id]
    return ok({"order_id": order_id, "count": len(refunds), "refunds": refunds})


@mcp.tool()
async def payments_refund(
    order_id: Annotated[str, Field(description="Order id, for example HT-1001")],
    line_id: Annotated[str, Field(description="Line on the order, for example L1")],
    amount: Annotated[int, Field(description="Amount to refund, in cents (17200 = $172.00)")],
    reason: Annotated[str, Field(description="Short reason, kept on the refund record")],
    idempotency_key: Annotated[
        str,
        Field(description="Same key on every retry of the same refund. A repeat returns the first result."),
    ],
    ctx: Context,
) -> CallToolResult:
    """Refund part or all of one order line to the original payment method. Needs a write token."""
    if server.scope_of(ctx) != "write":
        return fail("forbidden", "this token can only read; payments_refund needs a write token")

    fault = await server.planned_fault("payments_refund")
    if fault == "unavailable":
        return fail("service_unavailable", "payments is temporarily unavailable")

    request = {"order_id": order_id, "line_id": line_id, "amount": amount}
    seen = server.data["idempotency"].get(idempotency_key)
    if seen is not None:
        if seen["request"] != request:
            return fail("idempotency_key_reused", "this key was already used for a different refund")
        return ok({**seen["result"], "idempotent_replay": True})

    order = server.data["orders"].get(order_id)
    line = next((l for l in order["lines"] if l["line_id"] == line_id), None) if order else None
    if line is None:
        return fail("not_found", f"no line {line_id} on order {order_id}")
    if amount <= 0:
        return fail("invalid_argument", "amount must be more than 0")
    # This mock checks each refund against the price of the line. (Many real providers also cap
    # the running total per charge. That is a useful backstop, but most side effects, such as
    # emails, shipments and store credit, have no such cap, so the idempotency key is the fix.)
    if amount > line["paid"]:
        return fail("exceeds_paid", f"amount {amount} is more than the {line['paid']} paid for {line_id}")

    refund = {
        "refund_id": f"re_{len(server.data['refunds']) + 1:04d}",
        **request,
        "reason": reason,
        "idempotency_key": idempotency_key,
    }
    server.data["refunds"].append(refund)
    server.data["idempotency"][idempotency_key] = {"request": request, "result": refund}

    if fault == "drop_response":
        # The refund is done, but the caller never hears about it.
        return fail("service_unavailable", "upstream timed out before replying")
    return ok(refund)


if __name__ == "__main__":
    server.run(int(os.environ.get("PAYMENTS_PORT", "8102")))
