"""The four front-door tools as plain async functions.

Nothing here knows about HTTP, MCP or the relay. The MCP server (server.py) and a
relay loop can both call the same FrontDoor, so the rules are written once:

    describe      answers at once; it is the health check
    submit_order  records the order, answers within 10 s, works in the background;
                  the same order_id twice is one order
    order_status  reads the order's state
    deliver       passes the request to the product's live version; the same
                  request_id twice returns the first answer and changes nothing

The back office (which builds products) and the traffic channel (which runs them)
are plugged in. Until they exist, the stand-ins below keep the contract honest.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from typing import Any, Protocol

from harness.config import HARNESS_NAME, HARNESS_VERSION, Settings
from harness.frontdoor.store import Store
from harness.guiderails.run_guard import RunGuard

DEFERRED_FOR_TIME = "accepted; still working, will finish in the background"

log = logging.getLogger("harness.frontdoor")

SUMMARY_LIMIT = 2000
DELIVERY_STATUSES = ("handled", "deferred", "rejected")


class BackOffice(Protocol):
    """Builds or changes a product for one order, updating its state in the store."""

    async def run_order(self, order: dict[str, Any], product_id: str, store: Store) -> None: ...


class Traffic(Protocol):
    """Runs one delivery on the product's live version.

    Returns {"status", "summary"?, "served_by_version"} or None when the product
    has no live version.
    """

    async def deliver(self, request: dict[str, Any]) -> dict[str, Any] | None: ...


class BackOfficeNotBuilt:
    """Stand-in: the order is kept, queued, with a plain note."""

    async def run_order(self, order: dict[str, Any], product_id: str, store: Store) -> None:
        store.set_order_state(order["order_key"], "queued", note="back office not built yet")


class NoTraffic:
    """Stand-in until a product is deployed: no product has a live version."""

    async def deliver(self, request: dict[str, Any]) -> dict[str, Any] | None:
        return None


class FrontDoor:
    def __init__(self, settings: Settings, store: Store, back_office: BackOffice, traffic: Traffic,
                 guard: RunGuard | None = None):
        self.settings = settings
        self.store = store
        self.back_office = back_office
        self.traffic = traffic
        self.guard = guard
        self._background: set[asyncio.Task] = set()
        self._in_flight: dict[str, asyncio.Future] = {}
        self.current_run: str | None = store.latest_run()   # deliveries belong to the latest run
        if guard is not None:
            guard.open_run(self.current_run)

    # ---- describe ---------------------------------------------------------------
    async def describe(self) -> dict[str, Any]:
        answer: dict[str, Any] = {
            "contract_version": "1", "name": HARNESS_NAME, "version": HARNESS_VERSION,
            "harnesses": ["harness/discovery agent loop", "app_kit desk (runtime)", "build, gate, deploy: code"],
            "models": sorted({self.settings.discovery_model, self.settings.desk_model}),
        }
        if self.settings.repo_url:
            answer["repo_url"] = self.settings.repo_url
        return answer

    # ---- submit_order -----------------------------------------------------------
    async def submit_order(self, order: dict[str, Any]) -> dict[str, Any]:
        order_id = order["order_id"]
        order["order_key"] = self.store.order_key(order.get("run_id"), order_id)
        existing = self.store.get_order(order_id, order.get("run_id") or "-")
        if existing:
            log.info("submit_order repeat order_id=%s", order_id)
            return json.loads(existing["answer_json"])

        kind = order.get("kind")
        if kind not in ("new_product", "change"):
            return {"accepted": False, "message": f"unknown kind {kind!r}; expected new_product or change"}
        if kind == "change" and not order.get("product_id"):
            return {"accepted": False, "message": "a change order needs product_id"}

        product_id = order.get("product_id") or order_id
        answer = {"accepted": True, "product_id": product_id, "message": f"{kind} order queued"}
        if not self.store.add_order(order, product_id, answer):
            # Another copy of this order won the race; give the answer it stored.
            return json.loads(self.store.get_order(order_id, order.get("run_id") or "-")["answer_json"])

        if order.get("run_id"):
            self.current_run = order["run_id"]
            if self.guard is not None:
                self.guard.open_run(order["run_id"])
        log.info("submit_order accepted order_id=%s kind=%s product_id=%s", order_id, kind, product_id)
        task = asyncio.create_task(self._run_order(order, product_id))
        self._background.add(task)
        task.add_done_callback(self._background.discard)
        return answer

    async def recover(self) -> dict[str, int]:
        """After a restart: resume the open run's orders that were mid-way, and re-run its deliveries
        whose background work died with the old process (review finding A-2). Both are safe to redo:
        mark_build_complete returns its first result, and every side effect carries a stable key."""
        run = self.current_run
        if not run:
            return {"orders": 0, "deliveries": 0}
        orders = self.store.interrupted_orders(run)
        for row in orders:
            self.store.set_order_state(row["order_key"], "failed", note="interrupted by a restart; resuming")
            order = json.loads(row["order_json"])
            order["order_key"] = row["order_key"]
            self.store.set_order_state(row["order_key"], "queued", note="resumed after a restart")
            self._spawn(self._run_order(order, row["product_id"]))
        deliveries = self.store.unfinished_deliveries(run)
        for row in deliveries:
            request = {"product_id": row["product_id"], "request_id": row["request_id"], "kind": row["kind"],
                       "virtual_now": row["virtual_now"], "payload": json.loads(row["payload_json"] or "null") or {}}
            work = asyncio.ensure_future(self.traffic.deliver(request))
            work.add_done_callback(lambda t, k=row["request_key"]: self._record_late(k, t))
        log.info("recovered run %s: %d orders resumed, %d deliveries re-run", run, len(orders), len(deliveries))
        return {"orders": len(orders), "deliveries": len(deliveries)}

    def _spawn(self, coro) -> None:
        task = asyncio.create_task(coro)
        self._background.add(task)
        task.add_done_callback(self._background.discard)

    async def retry_order(self, order_id: str) -> dict[str, Any]:
        """Operator action: run a stored, failed order again (logged in docs/problem-log.md)."""
        row = self.store.get_order(order_id)
        if not row or row["state"] != "failed":
            return {"retried": False, "why": "no failed order with that id"}
        order = json.loads(row["order_json"])
        order["order_key"] = row["order_key"]
        self.store.set_order_state(row["order_key"], "queued", note="retried by operator")
        task = asyncio.create_task(self._run_order(order, row["product_id"]))
        self._background.add(task)
        task.add_done_callback(self._background.discard)
        return {"retried": True, "order_key": row["order_key"]}

    async def _run_order(self, order: dict[str, Any], product_id: str) -> None:
        try:
            await self.back_office.run_order(order, product_id, self.store)
        except Exception as exc:  # the order fails; the front door keeps serving
            log.exception("order %s failed", order["order_id"])
            self.store.set_order_state(order["order_key"], "failed", note=f"{type(exc).__name__}: {exc}"[:500])

    # ---- order_status -----------------------------------------------------------
    async def order_status(self, order_id: str) -> dict[str, Any]:
        order = self.store.get_order(order_id)
        if not order:
            return {"state": "failed", "note": f"unknown order_id {order_id!r}"}
        answer: dict[str, Any] = {"state": order["state"]}
        for field in ("stage", "note", "release"):
            if order[field]:
                answer[field] = order[field]
        return answer

    # ---- deliver ----------------------------------------------------------------
    async def deliver(self, request: dict[str, Any], budget_s: float | None = None) -> dict[str, Any]:
        """budget_s: the time left before the caller's deadline (the relay item says it); the answer
        comes before it, as 'deferred' if the work is not done."""
        request_id = request["request_id"]
        key = f"{self.current_run or '-'}:{request_id}"
        stored = self.store.get_delivery(key)
        if stored:
            log.info("deliver repeat request_id=%s", request_id)
            return json.loads(stored["answer_json"])

        # A retry can arrive while the first copy is still running: wait for it.
        if key in self._in_flight:
            return await asyncio.shield(self._in_flight[key])

        if self.guard is not None and self.guard.killed(self.current_run):
            answer = {"request_id": request_id, "status": "rejected", "summary": "the run's kill switch is on; nothing was done"}
            self.store.add_delivery(key, self.current_run, request, answer, time.time())
            return answer

        first = asyncio.get_running_loop().create_future()
        self._in_flight[key] = first
        try:
            answer = await self._deliver_once(key, request, budget_s)
            first.set_result(answer)
            return answer
        except BaseException as exc:
            first.set_exception(exc)
            raise
        finally:
            del self._in_flight[key]

    async def _deliver_once(self, key: str, request: dict[str, Any], budget_s: float | None = None) -> dict[str, Any]:
        received_at = time.time()
        budget = self.settings.deliver_budget_s if budget_s is None else max(1.0, min(budget_s, self.settings.deliver_budget_s))
        live = getattr(self.traffic, "live_version", None)
        serving = live(request["product_id"]) if callable(live) else None  # the version this request went to
        work = asyncio.ensure_future(self.traffic.deliver(request))
        try:
            # shield: if we answer "deferred", the work carries on in the background.
            result = await asyncio.wait_for(asyncio.shield(work), timeout=budget)
            answer = self._answer(request, result)
        except asyncio.TimeoutError:
            answer = {
                "request_id": request["request_id"],
                "status": "deferred",
                "summary": DEFERRED_FOR_TIME,
            }
            if serving:
                answer["served_by_version"] = serving
            work.add_done_callback(lambda t: self._record_late(key, t))
        except Exception as exc:
            log.exception("deliver %s failed", request["request_id"])
            answer = {
                "request_id": request["request_id"],
                "status": "rejected",
                "summary": f"internal error: {type(exc).__name__}"[:SUMMARY_LIMIT],
            }
        self.store.add_delivery(key, self.current_run, request, answer, received_at)
        log.info("deliver request_id=%s status=%s", request["request_id"], answer["status"])
        return answer

    def _answer(self, request: dict[str, Any], result: dict[str, Any] | None) -> dict[str, Any]:
        if result is None:
            return {
                "request_id": request["request_id"],
                "status": "rejected",
                "summary": f"product {request['product_id']!r} has no live version",
            }
        status = result.get("status")
        if status not in DELIVERY_STATUSES:
            raise ValueError(f"app answered unknown status {status!r}")
        answer: dict[str, Any] = {"request_id": request["request_id"], "status": status}
        if result.get("served_by_version"):
            answer["served_by_version"] = str(result["served_by_version"])
        if result.get("summary"):
            answer["summary"] = str(result["summary"])[:SUMMARY_LIMIT]
        return answer

    def _record_late(self, key: str, task: asyncio.Future) -> None:
        if task.cancelled():
            final = {"status": "rejected", "summary": "cancelled"}
        elif task.exception():
            final = {"status": "rejected", "summary": f"error: {task.exception()!r}"[:SUMMARY_LIMIT]}
        else:
            final = task.result() or {"status": "rejected", "summary": "no live version"}
        self.store.finish_delivery(key, final)
