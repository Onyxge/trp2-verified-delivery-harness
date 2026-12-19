"""Restart recovery (finding A-2) and the run's kill switch, on a real FrontDoor with stand-ins."""

from __future__ import annotations

import asyncio
from pathlib import Path

from harness.config import Settings
from harness.frontdoor.service import FrontDoor
from harness.frontdoor.store import Store
from harness.guiderails.run_guard import RunGuard


class CountingBackOffice:
    def __init__(self):
        self.runs: list[str] = []

    async def run_order(self, order, product_id, store):
        self.runs.append(order["order_id"])
        store.set_order_state(order["order_key"], "live", release="1.0.0")


class Traffic:
    def __init__(self):
        self.calls: list[str] = []

    async def deliver(self, request):
        self.calls.append(request["request_id"])
        return {"status": "handled", "served_by_version": "1.0.0", "summary": "done"}


def _settings(tmp: Path) -> Settings:
    return Settings(host="127.0.0.1", port=0, whsec=None, allow_unsigned=True, state_dir=tmp,
                    deliver_budget_s=5, repo_url=None)


async def test_restart_resumes_an_order_left_mid_build(tmp_path: Path):
    store = Store(tmp_path / "db.sqlite")
    order = {"order_id": "o1", "run_id": "run-1", "kind": "new_product", "world": {}}
    store.add_order(order, "o1", {"accepted": True})
    store.set_order_state(store.order_key("run-1", "o1"), "building", stage="repository")   # then the process died
    back = CountingBackOffice()
    door = FrontDoor(_settings(tmp_path), store, back_office=back, traffic=Traffic())
    assert (await door.recover())["orders"] == 1
    await asyncio.sleep(0.05)
    assert back.runs == ["o1"] and (await door.order_status("o1"))["state"] == "live"


async def test_kill_switch_answers_rejected_and_does_nothing(tmp_path: Path):
    guard = RunGuard(tmp_path, budget_usd=5, max_calls=100)
    traffic = Traffic()
    door = FrontDoor(_settings(tmp_path), Store(tmp_path / "db.sqlite"), back_office=CountingBackOffice(),
                     traffic=traffic, guard=guard)
    await door.submit_order({"order_id": "o1", "run_id": "run-1", "kind": "new_product", "world": {}})
    guard.kill("run-1", "test")
    answer = await door.deliver({"product_id": "o1", "request_id": "r1", "kind": "ticket.created", "payload": {}})
    assert answer["status"] == "rejected" and "kill switch" in answer["summary"]
    assert traffic.calls == []
