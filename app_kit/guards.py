"""The desk's guiderails as pure functions: the code that decides whether money may move.

These are the parts the examiner checks and plants bugs in (harness/examiner/), so they hold
no client rules and touch no network. The desk (app_kit/desk.py) calls them on every tool call.

    idempotency_key(product, request_id, tool, args) -> the same key for the same call, always
    money_allowed(limit, approvals, tool, args, subjects) -> None, or raises PermissionError
    once_per_case(done, case, tool, request_id) -> None, or raises PermissionError
"""

from __future__ import annotations

import hashlib
import json
from typing import Any, Iterable


def idempotency_key(product_id: str, request_id: str, tool: str, args: dict[str, Any]) -> str:
    """A retried delivery repeats the same key, so the world does the side effect once."""
    basis = json.dumps([product_id, request_id, tool, args], sort_keys=True, default=str)
    return hashlib.sha256(basis.encode()).hexdigest()[:40]


def money_allowed(limit: int | None, approvals: Iterable[dict[str, Any]], tool: str,
                  args: dict[str, Any], subjects: set[str]) -> None:
    """Money at or below the limit may move. Above it, only with an approved approval for one of
    this case's subjects (ticket, order, request) covering at least the amount."""
    try:
        amount = int(args.get("amount"))
    except (TypeError, ValueError):
        raise ValueError(f"{tool}: amount must be an integer in minor units")
    if limit is None or amount <= limit:
        return
    targets = set(subjects) | {str(args.get("order_id"))}
    for decision in approvals:
        if (decision.get("decision") == "approved" and str(decision.get("subject")) in targets
                and int(decision.get("amount") or 0) >= amount):
            return
    raise PermissionError(
        f"guiderail: {tool} of {amount} is above the approval limit {limit} and has no approval. "
        "Request approval with teamchat_request_approval, then finish with status deferred.")


def once_per_case(done: dict[str, str], case: str, tool: str, request_id: str) -> None:
    """A money tool runs once per case: a re-sent request (new request_id) must not pay again."""
    done_by = done.get(f"{case}|{tool}")
    if done_by and done_by != request_id:
        raise PermissionError(
            f"guiderail: {tool} was already done for this case by request {done_by}; "
            "it must not happen twice. Check the order's payments and finish.")
