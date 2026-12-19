"""The desk's guiderails as pure functions: the code that decides whether money may move.

These are the parts the examiner checks and plants bugs in (harness/examiner/), so they hold
no client rules and touch no network. The desk (app_kit/desk.py) calls them on every tool call.

    money_amount(args)                     -> minor units a call moves (every *amount* field), or None
    money_allowed(limit, approvals, tool, amount, subjects, already)
                                           -> None, or raises PermissionError / ValueError
    once_per_case(done, case, tool, request_id)  -> None, or raises PermissionError
    idempotency_key(product, request_id, tool, args) -> the same key for the same call, always

The approval limit applies to everything one case moves, not to each call: two refunds of $200
on one ticket are $400 and need the approval a single $400 refund would (review finding B-9).
"""

from __future__ import annotations

import hashlib
import json
from typing import Any, Iterable

# Words the model writes freely. They must not change an idempotency key: a retry that rewords
# its reason is still the same action (review finding B-10).
FREE_TEXT = {"reason", "note", "notes", "text", "message", "body", "summary", "description", "comment", "memo"}


def idempotency_key(product_id: str, request_id: str, tool: str, args: dict[str, Any]) -> str:
    """A retried call repeats the same key, so the world does the side effect once."""
    stable = {k: v for k, v in args.items() if k not in FREE_TEXT}
    basis = json.dumps([product_id, request_id, tool, stable], sort_keys=True, default=str)
    return hashlib.sha256(basis.encode()).hexdigest()[:40]


def _minor(value: Any, name: str) -> int:
    """A whole number of minor units (cents). Fractions are refused, never rounded."""
    if isinstance(value, bool):
        raise ValueError(f"{name} must be a whole number of minor units, got {value!r}")
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, str) and value.strip().lstrip("-").isdigit():
        return int(value.strip())
    raise ValueError(f"{name} must be a whole number of minor units, got {value!r}")


def money_amount(args: dict[str, Any]) -> int | None:
    """What a call moves: the sum of every field whose name contains 'amount', at the top level or
    in a list of lines. None when the call names no amount."""
    total, found = 0, False
    for key, value in args.items():
        if "amount" in key.lower():
            total, found = total + _minor(value, key), True
        elif isinstance(value, list):
            for line in value:
                if isinstance(line, dict):
                    for k, v in line.items():
                        if "amount" in k.lower():
                            total, found = total + _minor(v, f"{key}[].{k}"), True
    return total if found else None


def money_allowed(limit: int | None, approvals: Iterable[dict[str, Any]], tool: str, amount: int,
                  subjects: set[str], already: int = 0) -> None:
    """The case's total (already moved + this call) at or below the limit may move. Above it, only
    with an approved approval for one of the case's subjects covering at least that total."""
    if amount < 0:
        raise ValueError(f"{tool}: amount must not be negative")
    if limit is None:
        return
    total = already + amount
    if total <= limit:
        return
    targets = set(subjects)
    for d in approvals:
        if (d.get("decision") == "approved" and str(d.get("subject")) in targets
                and int(d.get("amount") or 0) >= total):
            return
    raise PermissionError(
        f"guiderail: {tool} would bring this case to {total} (already {already}), above the approval "
        f"limit {limit}, with no approval covering it. Request approval with the team chat tool, "
        "then finish with status deferred.")


def once_per_case(done: dict[str, str], case: str, tool: str, request_id: str) -> None:
    """A money tool runs once per case: a re-sent request (new request_id) must not pay again."""
    done_by = done.get(f"{case}|{tool}")
    if done_by and done_by != request_id:
        raise PermissionError(
            f"guiderail: {tool} was already done for this case by request {done_by}; "
            "it must not happen twice. Check the order's payments and finish.")
