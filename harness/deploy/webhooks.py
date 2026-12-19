"""App webhooks: POST /apps/<product_id>/webhook (approval.decided, refund.settled, ...).

Signed like front-door calls, but with the run's world.webhook_secret. We answer 200 at once
(the world wants 2xx within 10 s), remember the webhook-id so a retry is not acted on twice,
and hand the event to the product's live version in the background.
"""

from __future__ import annotations

import asyncio
import json
import logging

from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from harness.deploy.fleet import Fleet
from harness.frontdoor.signing import SignatureError, verify
from harness.frontdoor.store import Store

log = logging.getLogger("harness.webhooks")


def make_app_webhook(fleet: Fleet, store: Store):
    background: set[asyncio.Task] = set()

    async def handle(request: Request) -> Response:
        product_id = request.path_params["product_id"]
        body = await request.body()
        h = request.headers
        secret = fleet.secrets.get(product_id)
        if not secret:   # no secret to check against: refuse rather than trust an unsigned event (finding A-6)
            log.warning("app webhook for %s refused: no webhook secret for this product", product_id)
            return JSONResponse({"error": "no webhook secret for this product"}, status_code=401)
        try:
            verify(secret, h.get("webhook-id"), h.get("webhook-timestamp"), h.get("webhook-signature"), body)
        except (SignatureError, ValueError, UnicodeError, TypeError) as exc:
            log.warning("app webhook for %s refused: %s", product_id, exc)
            return JSONResponse({"error": str(exc)}, status_code=401)
        webhook_id = h.get("webhook-id") or ""
        key = f"app:{product_id}:{webhook_id}"
        if webhook_id and store.seen_message(key):
            return JSONResponse({"ok": True, "repeat": True})
        store.remember_message(key, request.url.path, 200, "application/json", body)
        try:
            event = json.loads(body)
        except ValueError:
            return JSONResponse({"error": "body is not JSON"}, status_code=400)
        log.info("app webhook %s for %s: %s", webhook_id, product_id, event.get("type"))
        task = asyncio.create_task(fleet.webhook(product_id, event))
        background.add(task)
        task.add_done_callback(background.discard)
        return JSONResponse({"ok": True})

    return handle
