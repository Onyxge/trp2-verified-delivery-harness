import base64
import time

import pytest

from harness.frontdoor.signing import SignatureError, sign, verify

SECRET = "whsec_" + base64.b64encode(b"0123456789abcdef0123456789abcdef").decode()


def test_known_good_signature_passes():
    now = int(time.time())
    sig = sign(SECRET, "msg_1", now, b'{"a":1}')
    verify(SECRET, "msg_1", str(now), sig, b'{"a":1}')


def test_any_of_several_signatures_may_match():
    now = int(time.time())
    good = sign(SECRET, "msg_1", now, b"x")
    verify(SECRET, "msg_1", str(now), f"v1,bm9wZQ== {good}", b"x")


@pytest.mark.parametrize("body", [b"changed", b""])
def test_changed_body_fails(body):
    now = int(time.time())
    sig = sign(SECRET, "msg_1", now, b"original")
    with pytest.raises(SignatureError):
        verify(SECRET, "msg_1", str(now), sig, body)


def test_old_and_future_timestamps_fail():
    for offset in (-301, 301):
        ts = int(time.time()) + offset
        with pytest.raises(SignatureError):
            verify(SECRET, "m", str(ts), sign(SECRET, "m", ts, b"x"), b"x")


def test_missing_headers_fail():
    with pytest.raises(SignatureError):
        verify(SECRET, None, None, None, b"x")
