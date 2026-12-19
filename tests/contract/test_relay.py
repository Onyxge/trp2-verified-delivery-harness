"""The relay loop against a fake Sim Hours relay server (same four relay tools, in memory).

Checks: calls reach the front door and are answered with endpoint_reply; health is answered;
an item offered again with the same message_id gets the same reply without redoing the work;
an unknown tool gets an error reply, not a crash; a webhook reaches the product once.
"""

from __future__ import annotations

import asyncio
import socket
from pathlib import Path

import pytest
import uvicorn
from mcp.server.mcpserver import MCPServer
from mcp.server.transport_security import TransportSecuritySettings

from harness.config import Settings
from harness.frontdoor import relay as relay_module
from harness.frontdoor.relay import Relay
from harness.frontdoor.service import FrontDoor
from harness.frontdoor.store import Store

from .conftest import FakeTraffic, RecordingBackOffice


class FakeRelay:
    def __init__(self):
        self.queue: asyncio.Queue = asyncio.Queue()
        self.acked: list[str] = []
        self.replies: dict[str, list[dict]] = {}
        mcp = MCPServer(name="fake-relay")

        @mcp.tool()
        async def endpoint_inbox_next(wait_s: int = 0) -> dict:
            try:
                return {"item": await asyncio.wait_for(self.queue.get(), timeout=min(wait_s, 1))}
            except asyncio.TimeoutError:
                return {"item": None}

        @mcp.tool()
        async def endpoint_inbox_ack(message_id: str) -> dict:
            self.acked.append(message_id)
            return {"ok": True}

        @mcp.tool()
        async def endpoint_reply(message_id: str, output: dict | None = None, error: dict | None = None) -> dict:
            self.replies.setdefault(message_id, []).append({"output": output, "error": error})
            return {"ok": True}

        self.app = mcp.streamable_http_app(json_response=True, stateless_http=True,
                                           transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False))


class FakeFleet:
    def __init__(self):
        self.events: list[tuple[str, dict]] = []

    async def webhook(self, product_id, event):
        self.events.append((product_id, event))


async def _wait_for(check, timeout=10.0):
    for _ in range(int(timeout / 0.05)):
        if check():
            return
        await asyncio.sleep(0.05)
    raise AssertionError("timed out")


@pytest.fixture
async def setup(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(relay_module, "WAIT_S", 1)
    fake = FakeRelay()
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(fake.app, host="127.0.0.1", port=port, log_level="warning"))
    serving = asyncio.create_task(server.serve())
    await _wait_for(lambda: server.started)
    settings = Settings(host="127.0.0.1", port=0, whsec=None, allow_unsigned=True,
                        state_dir=tmp_path, deliver_budget_s=5, repo_url=None)
    store = Store(tmp_path / "frontdoor.sqlite")
    traffic, fleet = FakeTraffic(), FakeFleet()
    door = FrontDoor(settings, store, back_office=RecordingBackOffice(), traffic=traffic)
    relay = Relay(f"http://127.0.0.1:{port}/mcp", "swrelay.v1.test", door, fleet=fleet, store=store)
    running = asyncio.create_task(relay.run())
    yield fake, traffic, fleet
    running.cancel()
    server.should_exit = True
    await serving


async def test_call_health_probe_repeat_unknown_and_webhook(setup):
    fake, traffic, fleet = setup
    # the shapes endpoint_inbox_next documents: call/health {tool, args}; probe {request};
    # webhook {type, webhook_id, body} with run_id and no product_id
    await fake.queue.put({"message_id": "m0", "run_id": "run-1", "kind": "call", "tool": "submit_order",
                          "args": {"order_id": "p-live", "run_id": "run-1", "kind": "new_product", "world": {}}})
    await _wait_for(lambda: "m0" in fake.replies)
    assert fake.replies["m0"][0]["output"]["accepted"] is True

    deliver = {"tool": "deliver", "args": {"product_id": "p-live", "request_id": "r1", "kind": "ticket.created",
                                            "payload": {"ticket_id": "TK-1"}}}
    webhook = {"kind": "webhook", "run_id": None, "type": "approval.decided", "webhook_id": "wh1",   # live items carry run_id null
               "body": {"type": "approval.decided", "data": {"approval_id": "ap_1"}}}
    await fake.queue.put({"message_id": "m1", "run_id": "run-1", "kind": "call", **deliver})
    await fake.queue.put({"message_id": "m2", "kind": "health", "tool": "describe", "args": {}})
    await fake.queue.put({"message_id": "m3", "kind": "call", "tool": "nope", "args": {}})
    await fake.queue.put({"message_id": "m4", **webhook})
    await fake.queue.put({"message_id": "m5", "kind": "probe", "request": {"method": "GET", "path": "/health"}})
    await _wait_for(lambda: all(m in fake.replies for m in ("m1", "m2", "m3", "m4", "m5")))

    assert fake.replies["m1"][0]["output"]["status"] == "handled"
    assert fake.replies["m2"][0]["output"]["contract_version"] == "1"
    assert fake.replies["m3"][0]["error"]["code"] == "unknown_tool"
    assert fake.replies["m4"][0]["output"] == {}
    assert fake.replies["m5"][0]["output"]["status"] == 200

    # the same items offered again: the same reply, no second delivery, no second webhook
    await fake.queue.put({"message_id": "m1", "run_id": "run-1", "kind": "call", **deliver})
    await fake.queue.put({"message_id": "m4", **webhook})
    await _wait_for(lambda: len(fake.replies["m1"]) == 2 and len(fake.replies["m4"]) == 2)
    assert fake.replies["m1"][1] == fake.replies["m1"][0]
    assert traffic.calls.count("r1") == 1
    await _wait_for(lambda: len(fleet.events) == 1)
    assert fleet.events == [("p-live", {"type": "approval.decided", "data": {"approval_id": "ap_1"}})]
