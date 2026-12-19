"""The per-run guiderails: model budget and kill switch (harness/guiderails/run_guard.py)."""

from __future__ import annotations

from pathlib import Path

import pytest

from harness.guiderails.run_guard import RunGuard, RunStopped


def test_call_budget_stops_the_run_and_survives_a_restart(tmp_path: Path):
    guard = RunGuard(tmp_path, budget_usd=5.0, max_calls=3)
    guard.open_run("run-1")
    for _ in range(3):
        guard.before_model_call()
        guard.charge("z-ai/glm-5.3:free", 1000, 100)
    with pytest.raises(RunStopped, match="3 of 3 model calls"):
        guard.before_model_call()
    guard._save()
    again = RunGuard(tmp_path, budget_usd=5.0, max_calls=3)   # a restart keeps the spend
    again.open_run("run-1")
    with pytest.raises(RunStopped):
        again.before_model_call()
    again.open_run("run-2")                                     # a new run starts fresh
    again.before_model_call()


def test_usd_budget_counts_paid_models_only(tmp_path: Path):
    guard = RunGuard(tmp_path, budget_usd=0.01, max_calls=1000)
    guard.open_run("run-1")
    guard.charge("nvidia/nemotron-3-ultra-550b-a55b:free", 10_000_000, 1_000_000)   # free: $0
    guard.before_model_call()
    guard.charge("claude-sonnet-5-5", 10_000, 0)                                      # $0.02
    with pytest.raises(RunStopped, match="estimated"):
        guard.before_model_call()


def test_kill_switch_per_run_and_global_file(tmp_path: Path):
    guard = RunGuard(tmp_path, budget_usd=5.0, max_calls=100)
    guard.open_run("run-1")
    guard.kill("run-1", "operator")
    assert guard.killed("run-1") and not guard.killed("run-2")
    with pytest.raises(RunStopped, match="kill switch"):
        guard.before_model_call()
    (tmp_path / "KILL").write_text("stop everything")
    assert guard.killed("run-2")
