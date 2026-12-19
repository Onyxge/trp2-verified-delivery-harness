"""Standard Webhooks signatures (https://www.standardwebhooks.com/).

Sim Hours signs every call to the front door with three headers:

    webhook-id:        a unique id for this message (a retry reuses it)
    webhook-timestamp: unix seconds when it was sent
    webhook-signature: "v1,<base64 HMAC-SHA256 of '<id>.<timestamp>.<raw body>'>"
                       (several may be given, separated by spaces)

The key is the secret shown at registration, "whsec_<base64 bytes>".
We reject a bad signature and a timestamp more than 5 minutes off.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import time

TOLERANCE_SECONDS = 5 * 60


class SignatureError(Exception):
    """The request is not signed correctly; answer 401 and do nothing."""


def _key(secret: str) -> bytes:
    raw = secret.removeprefix("whsec_")
    try:
        return base64.b64decode(raw, validate=True)
    except ValueError as exc:  # binascii.Error is a ValueError
        raise ValueError("signing secret is not whsec_<base64>") from exc


def sign(secret: str, msg_id: str, timestamp: int | str, body: bytes) -> str:
    """Return the 'v1,<signature>' value for one message."""
    signed = f"{msg_id}.{timestamp}.".encode() + body
    digest = hmac.new(_key(secret), signed, hashlib.sha256).digest()
    return "v1," + base64.b64encode(digest).decode()


def verify(
    secret: str,
    msg_id: str | None,
    timestamp: str | None,
    signature_header: str | None,
    body: bytes,
    now: float | None = None,
) -> None:
    """Raise SignatureError unless the message is signed and fresh."""
    if not msg_id or not timestamp or not signature_header:
        raise SignatureError("missing webhook-id, webhook-timestamp or webhook-signature")
    try:
        sent_at = int(timestamp)
    except ValueError as exc:
        raise SignatureError("webhook-timestamp is not a number") from exc
    now = time.time() if now is None else now
    if abs(now - sent_at) > TOLERANCE_SECONDS:
        raise SignatureError("webhook-timestamp is more than 5 minutes off")

    expected = sign(secret, msg_id, timestamp, body)
    for candidate in signature_header.split():
        if hmac.compare_digest(candidate, expected):
            return
    raise SignatureError("no matching v1 signature")
