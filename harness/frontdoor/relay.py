"""The relay transport: the harness connects OUT to Sim Hours, so it needs no public address.

    loop:  endpoint_inbox_next(wait_s=25)  -> {message_id, run_id, kind, ..., deadline} or null
           endpoint_inbox_ack(message_id)  -> claim it
           handle it by kind:
               call     {tool, args}             -> the same front-door functions as HTTPS
               health   {tool, args}             -> describe
               probe    {request}                -> {status, body}
               webhook  {type, webhook_id, body} -> the run's product (approval.decided, ...);
                                                    the item has run_id, not product_id
           endpoint_reply(message_id, output={...} | error={code, message})

Rules from the brief: nothing is signed over the relay (the relay key is the guard); an item
not acknowledged is offered again after 30 s with the same message_id; at most 4 polls may
wait at once (we keep 3, one spare); output is at most 64 KiB.

A repeated message_id gets the first reply again without redoing the work. The front door's
own idempotency (order_id, request_id) still applies underneath.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from datetime import datetime
from collections import OrderedDict
from typing import Any

from harness.frontdoor.service import FrontDoor
from harness.world.client import WorldClient

log = logging.getLogger("harness.relay")

POLLERS = 3            # the relay allows at most 4 waiting polls
WAIT_S = 25            # the longest wait the relay accepts
MAX_OUTPUT = 64 * 1024
REPLY_MARGIN_S = 4.0   # time for endpoint_reply to reach Sim Hours before the item's deadline
ORDER_FIELDS = ("order_id", "run_id", "kind", "product_id", "client_name", "request_text",
                "world", "virtual_now", "model_gateway")


class ToolError(Exception):
    """An error answered to Sim Hours as {code, message}."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


def _find(item: dict[str, Any], *names: str) -> Any:
    """A field from the item, or from the nested objects relays commonly use for the body."""
    for container in (item, item.get("payload"), item.get("call"), item.get("data"), item.get("body")):
        if isinstance(container, dict):
            for name in names:
                if container.get(name) is not None:
                    return container[name]
    return None


class Relay:
    def __init__(self, url: str, key: str, door: FrontDoor, fleet=None, store=None) -> None:
        self.url = url
        self.door, self.fleet, self.store = door, fleet, store
        self.client = WorldClient(url, key, timeout=WAIT_S + 15, retries=4)
        self.replies: OrderedDict[str, dict[str, Any]] = OrderedDict()   # message_id -> reply sent
        self.working: dict[str, asyncio.Task] = {}
        self.shapes_logged: set[str] = set()
        self.background: set[asyncio.Task] = set()

    async def run(self) -> None:
        delay = 2.0
        while True:  # a slow network at start must not leave the harness up with no relay
            try:
                tools = {t["name"] for t in await self.client.tools()}
                break
            except Exception as exc:
                log.warning("relay connect failed: %s; retry in %.0fs", exc, delay)
                await asyncio.sleep(delay)
                delay = min(delay * 2, 30)
        log.info("relay connected to %s (tools: %s); %d pollers", self.url, ", ".join(sorted(tools)), POLLERS)
        await asyncio.gather(*(self._poll(n) for n in range(POLLERS)))

    # ---- the loop -----------------------------------------------------------------------
    async def _poll(self, n: int) -> None:
        delay = 1.0
        while True:
            try:
                result = await self.client.call("endpoint_inbox_next", {"wait_s": WAIT_S})
                delay = 1.0
            except Exception as exc:  # network trouble: wait and poll again, never give up
                log.warning("relay poll %d: %s; retry in %.0fs", n, exc, delay)
                await asyncio.sleep(delay)
                delay = min(delay * 2, 30)
                continue
            item = result.get("item", result) if isinstance(result, dict) else None
            if not isinstance(item, dict) or not item.get("message_id"):
                continue  # nothing arrived within wait_s
            message_id = item["message_id"]
            if message_id in self.replies:  # offered again: send the same reply, do nothing twice
                await self._send(message_id, self.replies[message_id])
                continue
            if message_id in self.working:  # already being handled by another poller
                continue
            if not await self._ack(message_id):
                continue
            task = asyncio.create_task(self._handle(item))
            self.working[message_id] = task
            task.add_done_callback(lambda _t, m=message_id: self.working.pop(m, None))

    async def _ack(self, message_id: str) -> bool:
        """Claim an item. The relay sometimes fails transiently, so retry quickly: an item that is
        not acknowledged comes back only after 30 s, too late for describe or submit_order."""
        for attempt, wait_s in enumerate((0, 0.5, 1.5)):
            await asyncio.sleep(wait_s)
            try:
                await self.client.call("endpoint_inbox_ack", {"message_id": message_id})
                return True
            except Exception as exc:
                log.warning("relay ack %s failed (attempt %d): %s", message_id, attempt + 1, exc)
        return False

    @staticmethod
    def _time_left(item: dict[str, Any]) -> float | None:
        """Seconds until the item's deadline, minus a margin for the reply to travel back."""
        deadline = item.get("deadline")
        try:
            if isinstance(deadline, str) and deadline:
                left = datetime.fromisoformat(deadline.replace("Z", "+00:00")).timestamp() - time.time()
            elif isinstance(item.get("deadline_ms"), (int, float)) and isinstance(item.get("sent_at"), str):
                sent = datetime.fromisoformat(item["sent_at"].replace("Z", "+00:00")).timestamp()
                left = sent + item["deadline_ms"] / 1000 - time.time()
            else:
                return None
        except ValueError:
            return None
        return left - REPLY_MARGIN_S

    async def _handle(self, item: dict[str, Any]) -> None:
        message_id, kind = item["message_id"], item.get("kind", "call")
        if kind not in self.shapes_logged:  # field names only: values can hold tokens
            self.shapes_logged.add(kind)
            log.info("relay first %s item: fields %s", kind, _shape(item))
        try:
            output = await self._dispatch(kind, item)
            reply = {"output": output}
        except Exception as exc:
            log.exception("relay %s %s failed", kind, message_id)
            code = getattr(exc, "code", None) or ("bad_request" if isinstance(exc, (ValueError, KeyError)) else "internal_error")
            reply = {"error": {"code": code, "message": f"{type(exc).__name__}: {exc}"[:500]}}
        self.replies[message_id] = reply
        while len(self.replies) > 2000:
            self.replies.popitem(last=False)
        await self._send(message_id, reply)

    async def _send(self, message_id: str, reply: dict[str, Any]) -> None:
        if "output" in reply and len(json.dumps(reply["output"], default=str)) > MAX_OUTPUT:
            reply = {"error": {"code": "output_too_large", "message": "output larger than 64 KiB"}}
        for attempt in range(5):
            try:
                await self.client.call("endpoint_reply", {"message_id": message_id, **reply})
                return
            except Exception as exc:
                log.warning("relay reply %s (attempt %d): %s", message_id, attempt + 1, exc)
                await asyncio.sleep(2 ** attempt)

    # ---- one item -------------------------------------------------------------------------
    async def _dispatch(self, kind: str, item: dict[str, Any]) -> Any:
        if kind == "probe":
            return await self._probe(item.get("request") or {})
        if kind == "webhook":
            return await self._webhook(item)
        tool = _find(item, "tool", "name", "tool_name", "method") or ("describe" if kind == "health" else None)
        args = _find(item, "args", "arguments", "input", "params") or {}
        if tool == "describe":
            return await self.door.describe()
        if tool == "submit_order":
            return await self.door.submit_order({f: args.get(f) for f in ORDER_FIELDS})
        if tool == "order_status":
            return await self.door.order_status(args["order_id"])
        if tool == "deliver":
            if not args.get("product_id") or not args.get("request_id"):
                raise ToolError("bad_request", "deliver needs product_id and request_id")
            return await self.door.deliver({
                "product_id": args["product_id"], "request_id": args["request_id"],
                "kind": args.get("kind") or "unknown", "virtual_now": args.get("virtual_now"),
                "payload": args.get("payload") or {},
            }, budget_s=self._time_left(item))
        raise ToolError("unknown_tool", f"unknown tool {tool!r}")

    async def _probe(self, request: dict[str, Any]) -> dict[str, Any]:
        """A probe asks for one of our https endpoints; over the relay only health exists."""
        path = str(request.get("path") or request.get("url") or "/health")
        if path.rstrip("/").endswith("health"):
            about = await self.door.describe()
            return {"status": 200, "body": {"ok": True, **about}}
        return {"status": 404, "body": {"error": f"no endpoint {path}"}}

    async def _webhook(self, item: dict[str, Any]) -> dict[str, Any]:
        """An app webhook. Answer at once (the world wants 2xx within 10 s); act in the background.
        Live relay items carry run_id null, so the product is the open run's (finding A-3). The
        webhook is remembered as seen only once it has a product to go to, so a retry is not lost."""
        event = _find(item, "body", "event", "data") or {}
        if isinstance(event, str):
            event = json.loads(event)
        event.setdefault("type", item.get("type"))
        run_id = item.get("run_id") or self.door.current_run
        product_id = _find(item, "product_id", "app_id") or (
            self.store.product_for_run(run_id) if self.store is not None and run_id else None)
        if self.fleet is None or not product_id:
            raise ToolError("unknown_product", f"no product for run {run_id}")
        webhook_id = _find(item, "webhook_id", "webhook-id") or item["message_id"]
        key = f"app:{product_id}:{webhook_id}"
        if self.store is not None:
            if self.store.seen_message(key):
                return {}
            self.store.remember_message(key, "relay:webhook", 200, "application/json", json.dumps(event).encode())
        log.info("relay webhook %s for %s: %s", webhook_id, product_id, event.get("type"))
        task = asyncio.create_task(self.fleet.webhook(product_id, event))
        self.background.add(task)
        task.add_done_callback(self.background.discard)
        return {}


def _shape(value: Any, depth: int = 0) -> Any:
    """The structure of an item without its values (for the log)."""
    if isinstance(value, dict) and depth < 3:
        return {k: _shape(v, depth + 1) for k, v in value.items()}
    return type(value).__name__
