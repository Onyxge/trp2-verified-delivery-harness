"""Demo step 3: handle a return ticket in plain code. No model is involved.

The code reads the ticket and the order, counts the days, works out the amount, and refunds
with an idempotency key built from the facts, retrying only temporary failures.

Run:
  uv run python -m support_app.refund_flow E1                  # the right way
  uv run python -m support_app.refund_flow E1 --random-key     # the bug: a new key per retry
  uv run python -m support_app.refund_flow E1 --amount 50000   # a permanent error
"""

from __future__ import annotations

import argparse
import asyncio
import uuid
from datetime import date

from support_app.config import load
from support_app.mcp_client import Deadline, Service, ToolCallFailed, call_with_retry, connect

# The demo shop's return policy, decided in code. (In Week 2 the harness discovers rules
# like these from the client's people; here they are fixed so the demo stays small.)
RETURN_WINDOW_DAYS = 30
RETURN_LABEL_FEE = 800  # $8.00, in cents


def money(cents: int) -> str:
    return f"${cents / 100:,.2f}"


async def refund_with_new_key_each_time(payments: Service, args: dict, log) -> dict:
    """THE BUG, on purpose: the kind of retry loop that looks fine but refunds twice."""
    for attempt in range(1, 5):
        args = {**args, "idempotency_key": f"refund-{uuid.uuid4().hex[:8]}"}  # a new key every time
        try:
            data = await payments.call("payments_refund", args)
            log(f"  attempt {attempt}: payments_refund (key {args['idempotency_key']}) → ok")
            return data
        except ToolCallFailed as failure:
            if not failure.transient:
                raise
            log(f"  attempt {attempt}: payments_refund (key {args['idempotency_key']}) → {failure.code} · retrying")
            await asyncio.sleep(0.5)
    raise RuntimeError("out of attempts")


async def handle_return(ticket_id: str, *, random_key: bool = False, amount: int | None = None, log=print) -> dict:
    s = load()
    deadline = Deadline(s.deadline_s)
    print(f"\n=== Handle ticket {ticket_id} in plain code (no model) ===")
    async with connect("helpdesk", s.helpdesk_url, s.helpdesk_token_write, s.call_timeout_s, log) as helpdesk, \
               connect("payments", s.payments_url, s.payments_token_write, s.call_timeout_s, log) as payments:

        log("read the ticket and the order")
        ticket = await call_with_retry(helpdesk, "helpdesk_get_ticket", {"ticket_id": ticket_id}, deadline=deadline, log=log)
        order = await call_with_retry(payments, "payments_get_order", {"order_id": ticket["order_id"]}, deadline=deadline, log=log)
        line = next(l for l in order["lines"] if l["line_id"] == ticket["line_id"])

        # --- the rules, in code ---------------------------------------------------------
        day = (date.fromisoformat(ticket["opened_on"]) - date.fromisoformat(order["delivered_on"])).days
        in_window = day <= RETURN_WINDOW_DAYS and not line["final_sale"]
        refund = amount if amount is not None else line["paid"] - RETURN_LABEL_FEE
        log(f"code: {line['name']}, paid {money(line['paid'])}, delivered {order['delivered_on']}, "
            f"ticket {ticket['opened_on']} → day {day} of {RETURN_WINDOW_DAYS}")
        if not in_window:
            log("code: outside the return window → not a refund; hand to a person")
            return {"outcome": "with_person"}
        if amount is None:
            log(f"code: refund = {money(line['paid'])} − {money(RETURN_LABEL_FEE)} label = {money(refund)}")
        else:
            log(f"code: refund amount overridden to {money(refund)} (to show a permanent error)")

        # --- the side effect, with a key built from the facts ---------------------------
        args = {"order_id": order["order_id"], "line_id": line["line_id"], "amount": refund,
                "reason": f"return within {RETURN_WINDOW_DAYS} days, day {day}"}
        try:
            if random_key:
                log("payments_refund with a NEW random key on each attempt (the bug)")
                await refund_with_new_key_each_time(payments, args, log)
            else:
                key = f"refund:{ticket_id}:{line['line_id']}"
                log(f"payments_refund with idempotency key {key} (the same on every attempt)")
                await call_with_retry(payments, "payments_refund", {**args, "idempotency_key": key}, deadline=deadline, log=log)
        except ToolCallFailed as failure:
            log(f"→ {failure.code}: {failure.message}")
            log("→ permanent: don't retry. Hand the ticket to a person with a note.")
            await call_with_retry(helpdesk, "helpdesk_set_status", {
                "ticket_id": ticket_id, "status": "with_person",
                "note": f"Refund refused: {failure.code}: {failure.message}",
                "idempotency_key": f"status:{ticket_id}:with_person"}, deadline=deadline, log=log)
            return {"outcome": "with_person", "error": failure.code}

        # --- check what actually happened ---------------------------------------------
        ledger = await payments.call("payments_list_refunds", {"order_id": order["order_id"]})
        total = sum(r["amount"] for r in ledger["refunds"])
        print(f"\nLEDGER  {order['order_id']}: {ledger['count']} refund(s), {money(total)} in total")
        for r in ledger["refunds"]:
            print(f"        {r['refund_id']}  {money(r['amount'])}  key {r['idempotency_key']}")

        await call_with_retry(helpdesk, "helpdesk_reply", {
            "ticket_id": ticket_id,
            "text": f"Your refund of {money(refund)} is on its way ({money(line['paid'])} less the {money(RETURN_LABEL_FEE)} return label).",
            "idempotency_key": f"reply:{ticket_id}:refund"}, deadline=deadline, log=log)
        await call_with_retry(helpdesk, "helpdesk_set_status", {
            "ticket_id": ticket_id, "status": "solved", "note": f"Refunded {money(refund)}",
            "idempotency_key": f"status:{ticket_id}:solved"}, deadline=deadline, log=log)
        return {"outcome": "solved", "refunds": ledger["count"], "total": total}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("ticket_id")
    parser.add_argument("--random-key", action="store_true", help="use a new random key on each retry (the bug)")
    parser.add_argument("--amount", type=int, help="override the refund amount in cents (to show a permanent error)")
    args = parser.parse_args()
    asyncio.run(handle_return(args.ticket_id, random_key=args.random_key, amount=args.amount))


if __name__ == "__main__":
    main()
