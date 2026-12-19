"""Checks that every demo step behaves the way the slides say it does.

Starts the three mock servers on test ports with throwaway tokens. No model is called.
Run: ./demo.sh test   (or: uv run pytest -q)
"""

from __future__ import annotations

import os
import subprocess
import sys
import time

import httpx
import pytest

PORTS = {"helpdesk": 8301, "payments": 8302, "shipping": 8303}
ENV = {
    "HELPDESK_URL": f"http://127.0.0.1:{PORTS['helpdesk']}/mcp",
    "PAYMENTS_URL": f"http://127.0.0.1:{PORTS['payments']}/mcp",
    "SHIPPING_URL": f"http://127.0.0.1:{PORTS['shipping']}/mcp",
    "HELPDESK_PORT": str(PORTS["helpdesk"]),
    "PAYMENTS_PORT": str(PORTS["payments"]),
    "SHIPPING_PORT": str(PORTS["shipping"]),
    "HELPDESK_TOKEN_READ": "test-hd-read", "HELPDESK_TOKEN_WRITE": "test-hd-write",
    "PAYMENTS_TOKEN_READ": "test-pay-read", "PAYMENTS_TOKEN_WRITE": "test-pay-write",
    "SHIPPING_TOKEN": "test-ship",
    "CALL_TIMEOUT_S": "2", "DEADLINE_S": "60",
}
os.environ.update(ENV)  # before the app reads its configuration

from support_app.config import load  # noqa: E402
from support_app.mcp_client import ToolCallFailed, connect  # noqa: E402
from support_app.refund_flow import handle_return  # noqa: E402
from support_app.triage_agent import FAIL_CLOSED, READ_ONLY_TOOLS, Route  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def servers():
    procs = [
        subprocess.Popen([sys.executable, "-m", f"servers.{name}"], env={**os.environ, **ENV},
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for name in ("helpdesk_server", "payments_server", "shipping_tracker_server")
    ]
    for port in PORTS.values():
        for _ in range(80):
            try:
                if httpx.get(f"http://127.0.0.1:{port}/_health").status_code == 200:
                    break
            except httpx.HTTPError:
                time.sleep(0.25)
    yield
    for p in procs:
        p.terminate()


@pytest.fixture(autouse=True)
def reset():
    for port in PORTS.values():
        httpx.post(f"http://127.0.0.1:{port}/_reset")


def fault(tool: str, mode: str, count: int) -> None:
    httpx.post(f"http://127.0.0.1:{PORTS['payments']}/_faults", json={"tool": tool, "mode": mode, "count": count})


class Lines(list):
    def __call__(self, line: str) -> None:
        self.append(line)


async def test_discover_lists_tools_with_required_fields():
    s = load()
    async with connect("payments", s.payments_url, s.payments_token_read, s.call_timeout_s, Lines()) as payments:
        tools = {t.name: t for t in await payments.list_tools()}
    assert set(tools) == {"payments_get_order", "payments_list_refunds", "payments_refund"}
    assert "idempotency_key" in tools["payments_refund"].inputSchema["required"]


async def test_e1_refunds_172_once():
    result = await handle_return("E1", log=Lines())
    assert result == {"outcome": "solved", "refunds": 1, "total": 17200}


async def test_temporary_failures_are_retried_and_refund_happens_once():
    fault("payments_get_order", "timeout", 1)
    fault("payments_refund", "unavailable", 2)
    log = Lines()
    result = await handle_return("E1", log=log)
    assert result["refunds"] == 1
    assert sum("payments_refund → service_unavailable (temporary)" in line for line in log) == 2


async def test_lost_response_with_same_key_refunds_once():
    fault("payments_refund", "drop_response", 1)
    assert (await handle_return("E1", log=Lines()))["refunds"] == 1


async def test_lost_response_with_random_key_refunds_twice():
    fault("payments_refund", "drop_response", 1)
    result = await handle_return("E1", random_key=True, log=Lines())
    assert result["refunds"] == 2 and result["total"] == 34400


async def test_permanent_error_is_not_retried_and_goes_to_a_person():
    log = Lines()
    result = await handle_return("E1", amount=50000, log=log)
    assert result == {"outcome": "with_person", "error": "exceeds_paid"}
    assert sum(line.startswith("  attempt") and "payments_refund" in line for line in log) == 1


async def test_read_token_cannot_refund():
    s = load()
    async with connect("payments", s.payments_url, s.payments_token_read, s.call_timeout_s, Lines()) as payments:
        with pytest.raises(ToolCallFailed) as failure:
            await payments.call("payments_refund", {"order_id": "HT-1001", "line_id": "L1", "amount": 100,
                                                    "reason": "t", "idempotency_key": "t"})
    assert failure.value.code == "forbidden"


async def test_unknown_token_is_refused():
    s = load()
    with pytest.raises(ConnectionError, match="401"):
        async with connect("payments", s.payments_url, "not-a-token", s.call_timeout_s, Lines()):
            pass


def test_model_gets_only_read_tools():
    assert READ_ONLY_TOOLS == {"helpdesk_get_ticket", "payments_get_order", "payments_list_refunds"}


def test_route_is_validated():
    assert Route.model_validate({"route": "person", "rule": "R11", "reason": "injury"}).route == "person"
    with pytest.raises(ValueError):
        Route.model_validate({"route": "refund_now", "rule": "R11", "reason": "x"})
    assert FAIL_CLOSED.route == "person"
