"""ledger/<product_id>.jsonl: one line per stage run (and per delivery), with time and model usage.

Every figure in RESULTS.md is computed from these lines by scripts/records.py; none is typed.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any


class Ledger:
    def __init__(self, root: Path):
        self.root = root

    def write(self, product_id: str, entry: dict[str, Any]) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        with (self.root / f"{product_id}.jsonl").open("a") as f:
            f.write(json.dumps({"at": time.time(), **entry}, default=str) + "\n")
