"""The front door as an MCP server over Streamable HTTP (Factory contract v1).

    POST /mcp     the four tools; every request must carry a valid Standard Webhooks
                  signature (signing.py); a repeated webhook-id gets the first answer back
    GET  /health  plain liveness for us and for release records

Choices (see docs/decision-log.md):
  * stateless + JSON responses, no SSE streams: quick tunnels do not carry SSE,
    and each Sim Hours call stands alone.
  * the SDK's DNS-rebinding guard is off: it only allows a localhost Host header,
    which would refuse every call through the tunnel. The signature is our guard.
"""

from __future__ import annotations

import json
import logging
from typing import Any

from mcp.server.mcpserver import MCPServer
from mcp.server.transport_security import TransportSecuritySettings
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from harness.config import HARNESS_NAME, HARNESS_VERSION, Settings
from harness.frontdoor.service import FrontDoor
from harness.frontdoor.signing import SignatureError, sign, verify
from harness.frontdoor.store import Store

MAX_BODY = 4 * 1024 * 1024   # the SDK's own cap; applied before the signature check

log = logging.getLogger("harness.frontdoor")

SIGNED_PATHS = ("/mcp",)


def build_mcp(door: FrontDoor, app_webhook=None) -> MCPServer:
    mcp = MCPServer(name=HARNESS_NAME, version=HARNESS_VERSION)

    @mcp.tool(description="Who this harness is. Answers within 5 s; it is the health check.")
    async def describe() -> dict[str, Any]:
        return await door.describe()

    @mcp.tool(description="Accept a new_product or change order; answers within 10 s and works in the background.")
    async def submit_order(
        order_id: str,
        kind: str,
        world: dict[str, Any],
        run_id: str | None = None,
        product_id: str | None = None,
        client_name: str | None = None,
        request_text: str | None = None,
        virtual_now: str | None = None,
        model_gateway: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        order = {
            "order_id": order_id,
            "run_id": run_id,
            "kind": kind,
            "product_id": product_id,
            "client_name": client_name,
            "request_text": request_text,
            "world": world,
            "virtual_now": virtual_now,
            "model_gateway": model_gateway,
        }
        return await door.submit_order(order)

    @mcp.tool(description="The state of an order: queued, discovering, building, testing, deploying, live or failed.")
    async def order_status(order_id: str) -> dict[str, Any]:
        return await door.order_status(order_id)

    @mcp.tool(description="Serve one request through the product's live version. Same request_id, same answer.")
    async def deliver(
        product_id: str,
        request_id: str,
        kind: str,
        virtual_now: str | None = None,
        payload: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        return await door.deliver(
            {
                "product_id": product_id,
                "request_id": request_id,
                "kind": kind,
                "virtual_now": virtual_now,
                "payload": payload or {},
            }
        )

    @mcp.custom_route("/health", methods=["GET"])
    async def health(request: Request) -> Response:
        return JSONResponse({"ok": True, "name": HARNESS_NAME, "version": HARNESS_VERSION})

    @mcp.custom_route("/admin/retry/{order_id}", methods=["POST"])
    async def admin_retry(request: Request) -> Response:
        """Re-run a failed order's back office. Local only (no X-Forwarded-For = not via the tunnel)."""
        import os
        if request.headers.get("x-forwarded-for") or request.client.host not in ("127.0.0.1", "::1"):
            return JSONResponse({"error": "local only"}, status_code=403)
        if request.headers.get("x-admin-token") != os.environ.get("HARNESS_ADMIN_TOKEN", "\0"):
            return JSONResponse({"error": "bad token"}, status_code=403)
        return JSONResponse(await door.retry_order(request.path_params["order_id"]))

    @mcp.custom_route("/admin/kill/{run_id}", methods=["POST"])
    async def admin_kill(request: Request) -> Response:
        """The kill switch for one run. Local only (no X-Forwarded-For = not via the tunnel)."""
        import os
        if request.headers.get("x-forwarded-for") or request.client.host not in ("127.0.0.1", "::1"):
            return JSONResponse({"error": "local only"}, status_code=403)
        if request.headers.get("x-admin-token") != os.environ.get("HARNESS_ADMIN_TOKEN", "\0"):
            return JSONResponse({"error": "bad token"}, status_code=403)
        if door.guard is None:
            return JSONResponse({"error": "no run guard"}, status_code=409)
        return JSONResponse(door.guard.kill(request.path_params["run_id"], "operator, via /admin/kill"))

    if app_webhook is not None:
        @mcp.custom_route("/apps/{product_id}/webhook", methods=["POST"])
        async def app_webhook_route(request: Request) -> Response:
            return await app_webhook(request)

    return mcp


class SignedMessages:
    """ASGI middleware for SIGNED_PATHS.

    1. Read the raw body and check the signature (401 and nothing else if wrong).
    2. If this webhook-id was answered before, send that same answer again.
    3. Otherwise pass the request on, and remember a 2xx answer under its webhook-id.
    """

    def __init__(self, app, store: Store, secret: str | None):
        self.app = app
        self.store = store
        self.secret = secret

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or not scope["path"].rstrip("/").endswith(SIGNED_PATHS):
            return await self.app(scope, receive, send)

        chunks, size, more = [], 0, True
        while more:
            message = await receive()
            chunk = message.get("body", b"")
            size += len(chunk)
            if size > MAX_BODY:   # read nothing more before the signature is known to be good (finding A-5)
                return await _send_json(send, 413, {"error": {"code": "too_large", "message": f"body over {MAX_BODY} bytes"}})
            chunks.append(chunk)
            more = message.get("more_body", False)
        body = b"".join(chunks)

        try:
            headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope["headers"]}
        except UnicodeDecodeError:  # cannot happen with latin-1, kept as a guard
            return await _send_json(send, 400, {"error": {"code": "bad_headers", "message": "unreadable headers"}})
        webhook_id = headers.get("webhook-id")
        if self.secret:
            try:
                verify(self.secret, webhook_id, headers.get("webhook-timestamp"), headers.get("webhook-signature"), body)
            except (SignatureError, ValueError, UnicodeError, TypeError) as exc:
                log.warning("refused unsigned or badly signed call: %s", exc)
                return await _send_json(send, 401, {"error": {"code": "bad_signature", "message": str(exc)}})

        if webhook_id:
            seen = self.store.seen_message(webhook_id)
            if seen:
                log.info("repeated webhook-id %s: sending the first answer again", webhook_id)
                return await _send_raw(send, seen["status"], seen["content_type"], seen["body"])

        replayed = False

        async def replay_receive():
            nonlocal replayed
            if not replayed:
                replayed = True
                return {"type": "http.request", "body": body, "more_body": False}
            return await receive()

        captured = {"status": 0, "content_type": "application/json", "body": b""}

        async def capture_send(message):
            if message["type"] == "http.response.start":
                captured["status"] = message["status"]
                for k, v in message.get("headers", []):
                    if k.decode().lower() == "content-type":
                        captured["content_type"] = v.decode()
            elif message["type"] == "http.response.body":
                captured["body"] += message.get("body", b"")
            await send(message)

        await self.app(scope, replay_receive, capture_send)
        if webhook_id and 200 <= captured["status"] < 300:
            self.store.remember_message(
                webhook_id, scope["path"], captured["status"], captured["content_type"], captured["body"]
            )


async def _send_raw(send, status: int, content_type: str, body: bytes) -> None:
    await send(
        {
            "type": "http.response.start",
            "status": status,
            "headers": [(b"content-type", content_type.encode()), (b"content-length", str(len(body)).encode())],
        }
    )
    await send({"type": "http.response.body", "body": body})


async def _send_json(send, status: int, payload: dict) -> None:
    await _send_raw(send, status, "application/json", json.dumps(payload).encode())


def build_app(door: FrontDoor, app_webhook=None):
    """The whole ASGI app: MCP tools + /health, behind the signature check."""
    settings = door.settings
    if not settings.whsec and not settings.allow_unsigned:
        raise SystemExit(
            "SIMHOURS_WHSEC is not set. Put the whsec_… secret from Sim Hours in "
            "~/.config/trp2-harness/secrets.env, or set HARNESS_ALLOW_UNSIGNED=1 for local tests only."
        )
    if not settings.whsec:
        log.warning("HARNESS_ALLOW_UNSIGNED=1: accepting unsigned calls (local testing only)")
    else:
        try:  # a malformed secret must stop the start, not turn every signed call into a 500 (P-018)
            sign(settings.whsec, "startup-check", 0, b"")
        except ValueError:
            raise SystemExit(
                "SIMHOURS_WHSEC is not a valid whsec_<base64> secret. Copy it again from Sim Hours "
                "into ~/.config/trp2-harness/secrets.env."
            ) from None
    mcp = build_mcp(door, app_webhook)
    app = mcp.streamable_http_app(
        json_response=True,
        stateless_http=True,
        transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
        host=settings.host,
    )
    return SignedMessages(app, door.store, settings.whsec)
