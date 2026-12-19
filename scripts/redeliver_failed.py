"""Operator tool: work deliveries that failed with an internal error, on the product's live version.

Used on 16 Dec when the model key hit its spending cap mid-run (problem P-012). The world is
scored on its final state, so finishing those cases late still fixes their outcome. The front
door's first answer ("rejected") stays as it was; the result goes to final_json.

    uv run python scripts/redeliver_failed.py <run_id_prefix>
"""

import asyncio
import json
import sqlite3
import sys

from app_kit.desk import Desk, ProductState
from harness.config import Settings
from harness.models.llm import Claude


async def main(run_prefix: str) -> None:
    settings = Settings.from_env()
    db = sqlite3.connect(settings.state_dir / "frontdoor.sqlite")
    db.row_factory = sqlite3.Row
    rows = db.execute(
        "SELECT * FROM deliveries WHERE run_id LIKE ? AND final_json IS NULL "
        "AND json_extract(answer_json,'$.summary') LIKE 'internal error%' ORDER BY received_at",
        (run_prefix + "%",)).fetchall()
    registry = json.loads((settings.state_dir / "products.json").read_text())
    llm = Claude.from_env()
    gate = asyncio.Semaphore(4)

    async def one(row):
        entry = registry[row["product_id"]]
        live = entry["live"]
        v = entry["versions"][live]
        desk = Desk(llm, settings.desk_model, row["product_id"], live, v["mold"], v["world"]["mcp_url"],
                    v["world"]["app_token"], ProductState(row["product_id"]))
        request = {"product_id": row["product_id"], "request_id": row["request_id"], "kind": row["kind"],
                   "virtual_now": row["virtual_now"], "payload": json.loads(row["payload_json"])}
        async with gate:
            try:
                result = await desk.handle(request)
            except Exception as exc:
                result = {"status": "rejected", "summary": f"retry failed: {exc}"[:500]}
        db.execute("UPDATE deliveries SET final_json = ? WHERE request_key = ?",
                   (json.dumps({**result, "retried_by": "operator"}), row["request_key"]))
        db.commit()
        print(row["request_id"], result["status"], result.get("summary", "")[:150], flush=True)

    print(f"{len(rows)} failed deliveries to work", flush=True)
    await asyncio.gather(*(one(r) for r in rows))


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1]))
