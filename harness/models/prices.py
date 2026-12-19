"""Estimated cost of model usage: token counts x list price (prices.json). Free models cost 0.

This is an estimate, never a bill: the ledger and RESULTS.md label it so.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

_PRICES = json.loads((Path(__file__).with_name("prices.json")).read_text())


def estimate_usd(usage: dict[str, Any] | None) -> float:
    total = 0.0
    for model, u in (usage or {}).items():
        if model.endswith(_PRICES["free_suffix"]):
            continue
        p = _PRICES["per_million_usd"].get(model)
        if p:
            total += u.get("input_tokens", 0) / 1e6 * p["input"] + u.get("output_tokens", 0) / 1e6 * p["output"]
    return round(total, 6)


def tokens(usage: dict[str, Any] | None) -> dict[str, int]:
    out = {"calls": 0, "input_tokens": 0, "output_tokens": 0}
    for u in (usage or {}).values():
        for k in out:
            out[k] += int(u.get(k, 0))
    return out
