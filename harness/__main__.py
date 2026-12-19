"""Start the harness:  uv run python -m harness   (or scripts/run_local.sh)

HARNESS_TRANSPORT=https (default): Sim Hours calls our public address (a tunnel to $PORT).
HARNESS_TRANSPORT=relay: we connect out to Sim Hours' relay; $PORT stays local (health, admin).
"""

from __future__ import annotations

import asyncio
import logging
import time
from pathlib import Path

import uvicorn

from harness.build.backoffice import AgentBackOffice
from harness.config import Settings
from harness.deploy.fleet import Fleet
from harness.deploy.webhooks import make_app_webhook
from harness.frontdoor.relay import Relay
from harness.frontdoor.server import build_app
from harness.frontdoor.service import FrontDoor
from harness.frontdoor.store import Store
from harness.guiderails.run_guard import RunGuard
from harness.records.ledger import Ledger
from harness.models.llm import Claude


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)sZ %(levelname)s %(name)s %(message)s")
    logging.Formatter.converter = time.gmtime   # log times in UTC, so records do not depend on this machine's zone
    logging.getLogger("httpx").setLevel(logging.WARNING)
    settings = Settings.from_env()
    root, var = Path.cwd(), settings.state_dir.parent
    store = Store(settings.state_dir / "frontdoor.sqlite")
    guard = RunGuard.from_env(settings.state_dir)    # the run's model budget and kill switch
    llm = Claude.from_env()
    llm.guard = guard
    fleet = Fleet(llm, settings.desk_model, settings.state_dir, ledger=Ledger(root / "ledger"))
    fleet.restore()
    back_office = AgentBackOffice(llm, fleet, settings.discovery_model, settings.public_url, root, var, guard=guard)
    door = FrontDoor(settings, store, back_office=back_office, traffic=fleet, guard=guard)
    app = build_app(door, make_app_webhook(fleet, store))
    logging.getLogger("harness").info(
        "front door on http://%s:%s/mcp (signed=%s, public=%s, transport=%s)", settings.host, settings.port,
        bool(settings.whsec), settings.public_url, settings.transport)
    if settings.transport != "relay":
        server = uvicorn.Server(uvicorn.Config(app, host=settings.host, port=settings.port, log_level="info",
                                               proxy_headers=True))

        async def https() -> None:
            await door.recover()          # resume what a restart interrupted (finding A-2)
            await server.serve()

        asyncio.run(https())
        return
    if not settings.relay_key or not settings.relay_key.startswith("swrelay.v1."):
        raise SystemExit("HARNESS_TRANSPORT=relay needs SIMHOURS_RELAY_KEY=swrelay.v1.… in "
                         "~/.config/trp2-harness/secrets.env (shown once when you register a Relay endpoint).")
    if settings.public_url:
        raise SystemExit("Unset HARNESS_PUBLIC_URL for the relay: release records leave webhook_url out over the relay.")
    relay = Relay(settings.relay_url, settings.relay_key, door, fleet=fleet, store=store)
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=settings.port, log_level="info"))

    async def both() -> None:
        await door.recover()              # resume what a restart interrupted (finding A-2)
        await asyncio.gather(server.serve(), relay.run())

    asyncio.run(both())


if __name__ == "__main__":
    main()
