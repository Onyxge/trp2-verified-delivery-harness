"""Milestone 1: the Factory contract v1 checklist (docs/decision-log.md D-008).

One test per line of the checklist. Run:  uv run pytest tests/contract -q
"""

from __future__ import annotations

import time
import uuid

from harness.frontdoor.store import ORDER_STATES

from .conftest import SECRET, order


# ---- signatures -------------------------------------------------------------------

def test_unsigned_call_is_refused(frontdoor):
    assert frontdoor.post("tools/call", {"name": "describe", "arguments": {}}, signed=False).status_code == 401


def test_wrong_secret_is_refused(frontdoor):
    other = "whsec_" + "QUJDREVGR0hJSktMTU5PUFFSU1RVVldY"
    assert frontdoor.post("tools/call", {"name": "describe", "arguments": {}}, secret=other).status_code == 401


def test_timestamp_more_than_5_minutes_off_is_refused(frontdoor):
    old = int(time.time()) - 6 * 60
    assert frontdoor.post("tools/call", {"name": "describe", "arguments": {}}, timestamp=old).status_code == 401


def test_repeated_webhook_id_gets_the_first_answer_and_acts_once(frontdoor):
    wid = str(uuid.uuid4())
    params = {"name": "submit_order", "arguments": order("ord-dup-msg")}
    first = frontdoor.post("tools/call", params, webhook_id=wid)
    again = frontdoor.post("tools/call", params, webhook_id=wid)
    assert first.status_code == again.status_code == 200
    assert first.content == again.content
    time.sleep(0.2)
    assert frontdoor.back_office.started.count("ord-dup-msg") == 1


# ---- tools ------------------------------------------------------------------------

def test_exactly_the_four_tools(frontdoor):
    tools = frontdoor.post("tools/list").json()["result"]["tools"]
    assert sorted(t["name"] for t in tools) == ["deliver", "describe", "order_status", "submit_order"]


def test_describe_answers_within_5s(frontdoor):
    start = time.monotonic()
    out = frontdoor.tool("describe")
    assert time.monotonic() - start < 5
    assert out["contract_version"] == "1" and out["name"] and out["version"]


def test_submit_order_accepts_within_10s(frontdoor):
    start = time.monotonic()
    out = frontdoor.tool("submit_order", order("ord-new"))
    assert time.monotonic() - start < 10
    assert out["accepted"] is True and out["product_id"] == "ord-new"


def test_same_order_id_twice_is_one_order(frontdoor):
    first = frontdoor.tool("submit_order", order("ord-twice"))
    second = frontdoor.tool("submit_order", order("ord-twice"))  # new webhook-id, same order
    assert first == second
    time.sleep(0.2)
    assert frontdoor.back_office.started.count("ord-twice") == 1


def test_change_order_needs_product_id(frontdoor):
    ok = frontdoor.tool("submit_order", order("ord-chg", kind="change", product_id="ord-new"))
    assert ok["accepted"] is True and ok["product_id"] == "ord-new"
    bad = frontdoor.tool("submit_order", order("ord-chg-bad", kind="change"))
    assert bad["accepted"] is False


def test_order_status_uses_contract_states(frontdoor):
    frontdoor.tool("submit_order", order("ord-status"))
    time.sleep(0.2)
    start = time.monotonic()
    out = frontdoor.tool("order_status", {"order_id": "ord-status"})
    assert time.monotonic() - start < 5
    assert out["state"] in ORDER_STATES
    assert frontdoor.tool("order_status", {"order_id": "nope"})["state"] in ORDER_STATES


def test_deliver_routes_to_live_version_and_limits_summary(frontdoor):
    out = frontdoor.tool("deliver", {"product_id": "p-live", "request_id": "r-1", "kind": "ticket.created",
                                     "virtual_now": "2026-12-14T10:00:00Z", "payload": {"text": "hi"}})
    assert out["status"] == "handled" and out["served_by_version"] == "1.0.0"
    assert len(out["summary"]) <= 2000


def test_same_request_id_twice_returns_first_answer_and_changes_nothing(frontdoor):
    args = {"product_id": "p-live", "request_id": "r-twice", "kind": "ticket.created", "payload": {}}
    first = frontdoor.tool("deliver", args)
    second = frontdoor.tool("deliver", args)
    assert first == second
    assert frontdoor.traffic.calls.count("r-twice") == 1


def test_deliver_without_live_version_is_rejected_not_an_error(frontdoor):
    out = frontdoor.tool("deliver", {"product_id": "unknown", "request_id": "r-none", "kind": "ticket.created"})
    assert out["status"] == "rejected"


def test_slow_delivery_is_deferred_within_budget_and_finishes_later(frontdoor):
    start = time.monotonic()
    out = frontdoor.tool("deliver", {"product_id": "p-slow", "request_id": "r-slow", "kind": "ticket.created"})
    assert time.monotonic() - start < 2  # budget is 0.5 s in tests
    assert out["status"] == "deferred"
    time.sleep(1.0)
    row = frontdoor.door.store.get_delivery(f"{frontdoor.door.current_run or '-'}:r-slow")
    assert row["final_json"] and '"handled"' in row["final_json"]
    assert frontdoor.tool("deliver", {"product_id": "p-slow", "request_id": "r-slow",
                                      "kind": "ticket.created"})["status"] == "deferred"


def test_unknown_extra_fields_are_tolerated(frontdoor):
    out = frontdoor.tool("submit_order", order("ord-extra", something_new={"a": 1}))
    assert out["accepted"] is True


# ---- runs (P-009: a scenario run again reuses the same ids) -------------------------

def test_same_order_id_in_a_new_run_is_a_new_order(frontdoor):
    frontdoor.tool("submit_order", order("ord-rerun", run_id="run-A"))
    frontdoor.tool("submit_order", order("ord-rerun", run_id="run-B"))
    time.sleep(0.2)
    assert frontdoor.back_office.started.count("ord-rerun") == 2
    assert frontdoor.tool("order_status", {"order_id": "ord-rerun"})["state"] in ORDER_STATES


def test_same_request_id_in_a_new_run_is_a_new_delivery(frontdoor):
    args = {"product_id": "p-live", "request_id": "r-rerun", "kind": "ticket.created", "payload": {}}
    frontdoor.tool("submit_order", order("o-1", run_id="run-A"))
    frontdoor.tool("deliver", args)
    frontdoor.tool("submit_order", order("o-1", run_id="run-B"))
    frontdoor.tool("deliver", args)
    assert frontdoor.traffic.calls.count("r-rerun") == 2
