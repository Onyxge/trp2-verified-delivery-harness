"""The change-over: a delivery in flight finishes on the old version; the next goes to the new one."""

from __future__ import annotations

import asyncio
from pathlib import Path

from harness.deploy.fleet import Fleet


class SlowDesk:
    def __init__(self, version: str, delay: float):
        self.version, self.delay = version, delay

    async def handle(self, request):
        await asyncio.sleep(self.delay)
        return {"status": "handled", "served_by_version": self.version, "_meta": {}}


async def test_switch_keeps_serving_and_attributes_each_delivery(tmp_path: Path):
    fleet = Fleet(llm=None, desk_model="m", state_dir=tmp_path)
    fleet.versions[("p", "1.0.0")] = SlowDesk("1.0.0", 0.3)
    fleet.versions[("p", "2.0.0")] = SlowDesk("2.0.0", 0.0)
    fleet._registry["p"] = {"versions": {}, "live": None}
    fleet.switch("p", "1.0.0")
    in_flight = asyncio.create_task(fleet.deliver({"product_id": "p", "request_id": "r1"}))
    await asyncio.sleep(0.05)                      # r1 is running on 1.0.0
    fleet.switch("p", "2.0.0")                     # the change goes live mid-delivery
    after = await fleet.deliver({"product_id": "p", "request_id": "r2"})
    before = await in_flight
    assert before["served_by_version"] == "1.0.0"  # not dropped, finished where it started
    assert after["served_by_version"] == "2.0.0"   # the next request reaches the new version at once
