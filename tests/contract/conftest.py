"""A real front door on a free local port, called the way Sim Hours calls it."""

from __future__ import annotations

import asyncio
import base64
import json
import os
import socket
import threading
import time
import uuid
from pathlib import Path

import httpx
import pytest
import uvicorn

from harness.config import Settings
from harness.frontdoor.server import build_app
from harness.frontdoor.service import FrontDoor
from harness.frontdoor.signing import sign
from harness.frontdoor.store import Store

SECRET = "whsec_" + base64.b64encode(os.urandom(24)).decode()


class RecordingBackOffice:
    """Moves an order to 'discovering' and counts how often it was started."""

    def __init__(self):
        self.started: list[str] = []

    async def run_order(self, order, product_id, store):
        self.started.append(order["order_id"])
        store.set_order_state(order["order_key"], "discovering", stage="contract-test")


class FakeTraffic:
    """Product 'p-live' is live at version 1.0.0; 'p-slow' takes a while; others have no version."""

    def __init__(self):
        self.calls: list[str] = []
        self.slow_seconds = 1.0

    async def deliver(self, request):
        self.calls.append(request["request_id"])
        if request["product_id"] == "p-slow":
            await asyncio.sleep(self.slow_seconds)
            return {"status": "handled", "served_by_version": "1.0.0", "summary": "slow but done"}
        if request["product_id"] == "p-live":
            return {"status": "handled", "served_by_version": "1.0.0", "summary": "x" * 5000}
        return None


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Door:
    """Holds the running server and signs calls to it."""

    def __init__(self, url: str, door: FrontDoor, back_office, traffic):
        self.url = url
        self.door = door
        self.back_office = back_office
        self.traffic = traffic
        self._rpc_id = 0

    def post(self, method: str, params: dict | None = None, *, webhook_id: str | None = None,
             signed: bool = True, timestamp: int | None = None, secret: str = SECRET) -> httpx.Response:
        self._rpc_id += 1
        body = json.dumps({"jsonrpc": "2.0", "id": self._rpc_id, "method": method, "params": params or {}}).encode()
        headers = {"content-type": "application/json", "accept": "application/json, text/event-stream"}
        if signed:
            wid = webhook_id or str(uuid.uuid4())
            ts = str(timestamp if timestamp is not None else int(time.time()))
            headers.update({"webhook-id": wid, "webhook-timestamp": ts, "webhook-signature": sign(secret, wid, ts, body)})
        return httpx.post(self.url, content=body, headers=headers, timeout=30)

    def tool(self, name: str, arguments: dict | None = None, **kw) -> dict:
        r = self.post("tools/call", {"name": name, "arguments": arguments or {}}, **kw)
        assert r.status_code == 200, r.text
        result = r.json()["result"]
        assert result["isError"] is False, result
        return result["structuredContent"]


@pytest.fixture
def frontdoor(tmp_path: Path):
    port = _free_port()
    settings = Settings(host="127.0.0.1", port=port, whsec=SECRET, allow_unsigned=False,
                        state_dir=tmp_path, deliver_budget_s=0.5, repo_url=None)
    back_office, traffic = RecordingBackOffice(), FakeTraffic()
    door = FrontDoor(settings, Store(tmp_path / "frontdoor.sqlite"), back_office, traffic)
    server = uvicorn.Server(uvicorn.Config(build_app(door), host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    for _ in range(100):
        if server.started:
            break
        time.sleep(0.05)
    yield Door(f"http://127.0.0.1:{port}/mcp", door, back_office, traffic)
    server.should_exit = True
    thread.join(timeout=5)


def order(order_id: str | None = None, **overrides) -> dict:
    base = {
        "order_id": order_id or f"ord-{uuid.uuid4().hex[:8]}",
        "run_id": "run-1",
        "kind": "new_product",
        "client_name": "Test Client",
        "request_text": "Build us something.",
        "world": {"mcp_url": "https://world.example/mcp", "factory_token": "f", "app_token": "a",
                  "webhook_secret": "whsec_x", "inbound_url": "https://world.example/in",
                  "inbound_secret": "whsec_y", "expires_at": "2026-12-16T20:00:00Z"},
        "virtual_now": "2026-12-14T09:00:00Z",
    }
    base.update(overrides)
    return base
