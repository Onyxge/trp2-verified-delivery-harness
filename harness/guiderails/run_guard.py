"""Guiderails per run: a model budget and a kill switch.

    budget       every model call is charged to the open run. A run may spend at most
                 SIMHOURS_BUDGET_USD (estimated: tokens x list price, harness/models/prices.json)
                 and at most HARNESS_RUN_MAX_MODEL_CALLS calls (free models cost $0, so calls are
                 the budget that bites for them). Past either limit, model calls are refused.
    kill switch  POST /admin/kill/<run_id> (local only, x-admin-token) or a file var/state/KILL
                 (every run). While it is on, deliver acts on nothing and answers "rejected",
                 back-office stages stop, and model calls are refused.

Spend is saved in var/state/run_guard.json, so a restart in the middle of a run keeps counting.
Money above the approval limit and customer text as data are guarded elsewhere (app_kit/guards.py,
the desk's prompt); this module only limits how much the harness may do.
"""

from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path
from typing import Any

PRICES_FILE = Path(__file__).resolve().parents[1] / "models" / "prices.json"


class RunStopped(Exception):
    """The run's budget is spent or its kill switch is on: do nothing more for it."""


class RunGuard:
    def __init__(self, state_dir: Path, budget_usd: float, max_calls: int):
        self.path = state_dir / "run_guard.json"
        self.kill_file = state_dir / "KILL"
        self.budget_usd, self.max_calls = budget_usd, max_calls
        prices = json.loads(PRICES_FILE.read_text())
        self.prices, self.free_suffix = prices["per_million_usd"], prices["free_suffix"]
        self._lock = threading.Lock()
        self.runs: dict[str, dict[str, Any]] = json.loads(self.path.read_text()) if self.path.exists() else {}
        self.current: str | None = None

    @classmethod
    def from_env(cls, state_dir: Path) -> "RunGuard":
        return cls(state_dir, float(os.environ.get("SIMHOURS_BUDGET_USD") or 5.0),
                   int(os.environ.get("HARNESS_RUN_MAX_MODEL_CALLS") or 3000))

    # ---- which run ------------------------------------------------------------------------------
    def open_run(self, run_id: str | None) -> None:
        if not run_id:
            return
        with self._lock:
            self.current = run_id
            self.runs.setdefault(run_id, {"calls": 0, "usd": 0.0, "killed": False, "opened_at": time.time()})
            self._save()

    def _run(self) -> dict[str, Any] | None:
        return self.runs.get(self.current) if self.current else None

    # ---- the kill switch --------------------------------------------------------------------------
    def kill(self, run_id: str, reason: str) -> dict[str, Any]:
        with self._lock:
            run = self.runs.setdefault(run_id, {"calls": 0, "usd": 0.0, "opened_at": time.time()})
            run.update(killed=True, killed_at=time.time(), kill_reason=reason)
            self._save()
            return dict(run)

    def killed(self, run_id: str | None = None) -> bool:
        if self.kill_file.exists():
            return True
        run = self.runs.get(run_id or self.current or "")
        return bool(run and run.get("killed"))

    # ---- the budget ---------------------------------------------------------------------------------
    def before_model_call(self) -> None:
        """Raise RunStopped if the open run may not make another model call."""
        if self.killed():
            raise RunStopped("kill switch is on for this run")
        run = self._run()
        if run is None:
            return
        if run["calls"] >= self.max_calls:
            raise RunStopped(f"run budget spent: {run['calls']} of {self.max_calls} model calls")
        if run["usd"] >= self.budget_usd:
            raise RunStopped(f"run budget spent: ${run['usd']:.2f} of ${self.budget_usd:.2f} (estimated)")

    def charge(self, model: str, input_tokens: int, output_tokens: int) -> None:
        usd = 0.0
        if not model.endswith(self.free_suffix) and model in self.prices:
            p = self.prices[model]
            usd = input_tokens / 1e6 * p["input"] + output_tokens / 1e6 * p["output"]
        with self._lock:
            run = self._run()
            if run is None:
                return
            run["calls"] += 1
            run["usd"] = round(run["usd"] + usd, 6)
            if run["calls"] % 25 == 0 or usd:
                self._save()

    def status(self, run_id: str | None = None) -> dict[str, Any]:
        run = self.runs.get(run_id or self.current or "", {})
        return {"run_id": run_id or self.current, "calls": run.get("calls", 0), "max_calls": self.max_calls,
                "usd": run.get("usd", 0.0), "budget_usd": self.budget_usd, "killed": self.killed(run_id)}

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self.runs, indent=1))
