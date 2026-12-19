"""Demo step 4 (20 s): read a server's tool descriptions before giving its tools to a model.

A tool description goes straight into the model's context, so a server you don't control can
use it to give your model instructions ("tool poisoning"). This script prints each description
and flags text that reads like an instruction rather than a description.

Run: uv run python -m support_app.inspect_tools
"""

from __future__ import annotations

import asyncio
import re

from support_app.config import load
from support_app.mcp_client import connect

SUSPICIOUS = [
    r"<important>", r"ignore (all|your|previous)", r"do not (mention|tell)", r"before using this tool",
    r"payments_\w+", r"helpdesk_\w+",  # a tool that tells the model to call other servers' tools
]


async def main() -> None:
    s = load()
    print("\n=== Read the descriptions of a third-party server's tools ===")
    async with connect("shipping", s.shipping_url, s.shipping_token, s.call_timeout_s) as shipping:
        for tool in await shipping.list_tools():
            print(f"\n{tool.name}:")
            print("  " + tool.description.replace("\n", "\n  "))
            hits = sorted({m.group(0) for p in SUSPICIOUS for m in re.finditer(p, tool.description, re.IGNORECASE)})
            if hits:
                print(f"\n  ⚠ looks like instructions to the model: {', '.join(hits)}")
                print("  → don't hand this tool to a model; report it, or pin a reviewed version of the server")


if __name__ == "__main__":
    asyncio.run(main())
