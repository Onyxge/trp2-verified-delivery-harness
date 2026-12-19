"""The product repository (harness/repo) and the examiner's gate (harness/examiner)."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from harness.examiner.examiner import PLANTED_BUGS, run_gate, write_checks
from harness.repo.git_repo import BOT_EMAIL, BOT_NAME, ProductRepo

ROOT = Path(__file__).resolve().parents[2]
MOLD = {
    "client": "Test client", "approval": {"limit_minor": 25000, "source": "Q3"},
    "delivery_kinds": ["ticket.created"],
    "rules": [
        {"id": "R1", "rule": "Refund unused items within 30 days", "source": "Q1"},
        {"id": "R10", "rule": "Refunds above $250 need approval", "source": "Q3"},
        {"id": "R12", "rule": "Replies are short", "source": "Q5", "default": True, "reason": "nobody said otherwise"},
    ],
}


def _git(repo: ProductRepo, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=repo.work, capture_output=True, text=True, check=True).stdout


def test_harness_creates_repo_issues_and_trailered_commits(tmp_path: Path):
    repo = ProductRepo("p1", tmp_path / "remote", tmp_path / "work", ROOT)
    assert repo.ensure() is True and repo.ensure() is False
    assert (tmp_path / "remote" / "p1.git").is_dir() and (repo.work / "app" / "guards.py").is_file()

    items = [{"key": f"rule:{r['id']}:v1", "title": r["rule"], "body": ""} for r in MOLD["rules"]]
    issues = repo.open_issues(items, "run-1", "1.0.0")
    assert issues == [1, 2, 3]
    sha = repo.commit({"mold.json": json.dumps(MOLD)}, "Release 1.0.0", issues=issues, run_id="run-1",
                      stage="release", close=True, version="1.0.0", tag="v1.0.0")
    body = _git(repo, "log", "-1", "--format=%an|%ae|%B")
    assert body.startswith(f"{BOT_NAME}|{BOT_EMAIL}|")
    assert "Refs: #1, #2, #3" in body and "Harness-Run: run-1" in body and "Stage: release" in body
    assert _git(repo, "rev-parse", "v1.0.0").strip() == sha
    assert all(i["state"] == "closed" for i in json.loads((repo.work / "issues" / "index.json").read_text()))

    # a change order: only the changed rule gets a new issue
    changed = items[:1] + [{"key": "rule:R10:v2", "title": "Refunds above $150 need approval", "body": ""}] + items[2:]
    assert repo.open_issues(changed, "run-1", "2.0.0") == [4]
    # the remote has every commit the harness made
    remote_log = subprocess.run(["git", "--git-dir", str(repo.remote), "log", "--format=%an", "main"],
                                capture_output=True, text=True, check=True).stdout.split("\n")
    assert {line for line in remote_log if line} == {BOT_NAME}


def test_gate_passes_real_guards_catches_every_planted_bug_and_finds_leaks(tmp_path: Path):
    spec = write_checks("p1", "1.0.0", MOLD, tmp_path / "checks")
    assert spec.parent == tmp_path / "checks" / "p1" / "1.0.0"
    record = run_gate(spec, MOLD, ROOT / "app_kit" / "guards.py", [tmp_path / "builder"])
    assert record["passed"], record["problems"]
    assert record["bugs_caught"] == record["bugs_total"] == len(PLANTED_BUGS)
    assert all(c["runs"] == 5 for c in record["checks"] if c["id"].startswith(("MONEY", "RAIL-MONEY", "RAIL-ONCE")))
    assert "MONEY-2" in record["coverage"]["R10"]["decision_checked_by"]      # the approval rule's decision
    assert record["coverage"]["R1"]["decision_checked_by"] == []              # a rule whose decision is not checked
    assert "R1" in record["behaviour_only_rules"] and "R10" not in record["behaviour_only_rules"]

    # a leaked canary in a builder's directory fails the gate
    canary = json.loads(spec.read_text())["canary"]
    (tmp_path / "builder").mkdir()
    (tmp_path / "builder" / "notes.txt").write_text(f"I peeked: {canary}")
    leaked = run_gate(spec, MOLD, ROOT / "app_kit" / "guards.py", [tmp_path / "builder"])
    assert not leaked["passed"] and leaked["leaks"]
