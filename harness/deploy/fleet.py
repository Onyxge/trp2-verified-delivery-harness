"""Deployment and the traffic channel.

    fleet.deploy(product, version, mold, world)   start a version beside the old one
    fleet.switch(product, version)                 move live traffic to it (one assignment: no gap)
    await fleet.deliver(request)                   the front door's Traffic: route to the live version
    await fleet.webhook(product, event)            app webhooks (approval.decided, refund.settled)

A version is a Desk in this process. Deliveries already running on the old version finish
there; new ones go to the new version the instant `switch` runs. The registry is written to
var/state/products.json so a restarted harness serves the same live versions.
"""

from __future__ import annotations

import asyncio
import json
import logging
from pathlib import Path
from typing import Any

from app_kit.desk import Desk, ProductState
from harness.models.llm import Claude
from harness.records.ledger import Ledger

log = logging.getLogger("harness.deploy")


class Fleet:
    def __init__(self, llm: Claude, desk_model: str, state_dir: Path, ledger: Ledger | None = None):
        self.llm, self.desk_model = llm, desk_model
        self.ledger = ledger
        self.registry_path = state_dir / "products.json"
        self.state_dir = state_dir / "product_state"      # approvals, waiting cases, money moved (saved)
        self.versions: dict[tuple[str, str], Desk] = {}
        self.live: dict[str, Desk] = {}
        self.states: dict[str, ProductState] = {}
        self.secrets: dict[str, str | None] = {}     # product -> world.webhook_secret
        self._registry: dict[str, Any] = {}

    # ---- deploy and switch --------------------------------------------------------
    def deploy(self, product_id: str, version: str, mold: dict[str, Any], world: dict[str, Any],
               fresh: bool = False) -> Desk:
        """fresh=True: a new product (new run) starts with no approvals or pending cases."""
        path = self.state_dir / f"{product_id}.json"
        if fresh:
            self.states[product_id] = ProductState(product_id, path=path)
            self.states[product_id].save()
            self._registry[product_id] = {"versions": {}, "live": None}
        state = self.states.get(product_id) or ProductState.load(product_id, path)
        self.states[product_id] = state
        desk = Desk(self.llm, self.desk_model, product_id, version, mold, world["mcp_url"], world["app_token"], state)
        self.versions[(product_id, version)] = desk
        self.secrets[product_id] = world.get("webhook_secret")
        entry = self._registry.setdefault(product_id, {"versions": {}, "live": None})
        entry["versions"][version] = {"mold": mold, "world": world}
        self._save()
        log.info("deployed %s %s", product_id, version)
        return desk

    async def health(self, product_id: str, version: str) -> dict[str, Any]:
        """A version is healthy when it can reach the client's live services with its token and
        sees their tools. Traffic is switched only to a healthy version."""
        desk = self.versions[(product_id, version)]
        try:
            tools = await asyncio.wait_for(desk.world.tools(), timeout=30)
            return {"healthy": bool(tools), "tools": len(tools)}
        except Exception as exc:
            return {"healthy": False, "error": f"{type(exc).__name__}: {exc}"[:300]}

    def switch(self, product_id: str, version: str) -> None:
        self.live[product_id] = self.versions[(product_id, version)]
        self._registry[product_id]["live"] = version
        self._save()
        log.info("live: %s -> %s", product_id, version)

    def live_version(self, product_id: str) -> str | None:
        desk = self.live.get(product_id)
        return desk.version if desk else None

    def mold(self, product_id: str) -> dict[str, Any] | None:
        desk = self.live.get(product_id)
        return desk.mold if desk else None

    # ---- traffic ----------------------------------------------------------------------
    async def deliver(self, request: dict[str, Any]) -> dict[str, Any] | None:
        desk = self.live.get(request["product_id"])
        if desk is None:
            return None
        result = await desk.handle(request)
        meta = result.pop("_meta", {})
        if self.ledger is not None:
            self.ledger.write(request["product_id"], {
                "stage": "deliver", "request_id": request.get("request_id"), "kind": request.get("kind"),
                "version": result.get("served_by_version"), "status": result.get("status"),
                "seconds": meta.get("seconds"), "usage": meta.get("usage"), "routed_to": meta.get("model")})
        return result

    async def webhook(self, product_id: str, event: dict[str, Any]) -> None:
        desk = self.live.get(product_id)
        if desk is None:
            log.warning("webhook for %s with no live version", product_id)
            return
        kind, data = event.get("type"), event.get("data") or {}
        if kind == "approval.decided":
            resumed = await desk.on_approval(data)
            if resumed and self.ledger is not None:
                self.ledger.write(product_id, {"stage": "resume", "version": desk.version,
                                               "request_id": resumed.get("request_id"), "approval_id": resumed.get("approval_id"),
                                               "status": resumed.get("status"), "seconds": resumed.get("seconds"),
                                               "usage": resumed.get("usage"), "routed_to": resumed.get("model")})
        else:
            log.info("webhook %s for %s noted", kind, product_id)

    # ---- persistence ------------------------------------------------------------------
    def _save(self) -> None:
        self.registry_path.parent.mkdir(parents=True, exist_ok=True)
        self.registry_path.write_text(json.dumps(self._registry, indent=1))

    def restore(self) -> None:
        if not self.registry_path.exists():
            return
        saved = json.loads(self.registry_path.read_text())
        for product_id, entry in saved.items():
            for version, v in entry["versions"].items():
                self.deploy(product_id, version, v["mold"], v["world"])
            if entry.get("live"):
                self.switch(product_id, entry["live"])
        log.info("restored %d products", len(saved))
