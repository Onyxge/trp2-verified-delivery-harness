"""Product repositories and issues, created by the harness under its own identity.

Each product gets a git repository that the harness creates and owns:

    <SIMHOURS_GIT_REMOTE>/<product>.git    the remote (a bare repository; default ./var/remote)
    <SIMHOURS_WORKDIR>/<product>/           the harness's working copy (default ./var/workdir)

Issues are files in the repository (issues/<n>-<slug>.md, plus issues/index.json): one per
mold rule, opened by the harness when it builds a version and closed by the release commit.
Every commit is made by the harness's bot identity, never a person's, and carries trailers:

    Refs: #3, #4
    Harness-Run: <Sim Hours run id>
    Stage: build | release

A person never creates these repositories or issues; the back office calls this module.
The checks are NOT in here: they live under var/checks/, outside every working copy.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import time
from pathlib import Path
from typing import Any

BOT_NAME = "verified-delivery-harness[bot]"
BOT_EMAIL = "harness-bot@verified-delivery-harness.local"
KIT_FILES = ("app_kit/desk.py", "app_kit/guards.py")   # the harness-owned runtime every product runs on


def _slug(text: str, n: int = 40) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:n] or "item"


class ProductRepo:
    def __init__(self, product_id: str, remote_root: Path, work_root: Path, kit_root: Path):
        self.product_id = product_id
        self.remote = remote_root.resolve() / f"{product_id}.git"
        self.work = work_root.resolve() / product_id
        self.kit_root = kit_root

    @classmethod
    def from_env(cls, product_id: str, root: Path) -> "ProductRepo":
        remote = Path(os.environ.get("SIMHOURS_GIT_REMOTE") or "./var/remote")
        work = Path(os.environ.get("SIMHOURS_WORKDIR") or "./var/workdir")
        return cls(product_id, remote if remote.is_absolute() else root / remote,
                   work if work.is_absolute() else root / work, root)

    # ---- git, always as the bot -----------------------------------------------------------
    def _git(self, *args: str, cwd: Path | None = None) -> str:
        env = {**os.environ, "GIT_AUTHOR_NAME": BOT_NAME, "GIT_AUTHOR_EMAIL": BOT_EMAIL,
               "GIT_COMMITTER_NAME": BOT_NAME, "GIT_COMMITTER_EMAIL": BOT_EMAIL}
        out = subprocess.run(["git", *args], cwd=cwd or self.work, env=env, check=True,
                             capture_output=True, text=True)
        return out.stdout.strip()

    def ensure(self) -> bool:
        """Create the remote and the working copy if they do not exist. True if created now."""
        if (self.work / ".git").exists():
            return False
        self.remote.parent.mkdir(parents=True, exist_ok=True)
        self.work.parent.mkdir(parents=True, exist_ok=True)
        if not self.remote.exists():
            self._git("init", "--bare", "-b", "main", str(self.remote), cwd=self.remote.parent)
        self._git("clone", str(self.remote), str(self.work), cwd=self.work.parent)
        self._git("checkout", "-B", "main")
        (self.work / "README.md").write_text(
            f"# {self.product_id}\n\nCreated and maintained by the Verified Delivery Harness "
            f"({BOT_NAME}). Do not edit by hand: every commit names its issue and Sim Hours run.\n")
        for rel in KIT_FILES:  # the harness-owned runtime kit, copied in as the first commit
            dest = self.work / "app" / Path(rel).name
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text((self.kit_root / rel).read_text())
        (self.work / "issues").mkdir(exist_ok=True)
        (self.work / "issues" / "index.json").write_text("[]\n")
        self._git("add", "-A")
        self._git("commit", "-m", f"Create {self.product_id}\n\nStage: create\nHarness-Run: n/a")
        self._git("push", "-u", "origin", "main")
        return True

    # ---- issues ---------------------------------------------------------------------------
    def _index(self) -> list[dict[str, Any]]:
        return json.loads((self.work / "issues" / "index.json").read_text())

    def open_issues(self, items: list[dict[str, Any]], run_id: str | None, version: str) -> list[int]:
        """One issue per item ({key, title, body}). The key includes a digest of the item, so a change
        order opens issues only for rules that are new or changed; an open issue is reused, and a
        closed one with the same key means that rule is unchanged."""
        index, numbers = self._index(), []
        for item in items:
            existing = next((i for i in index if i["key"] == item["key"]), None)
            if existing:
                if existing["state"] == "open":
                    numbers.append(existing["number"])
                continue
            number = max((i["number"] for i in index), default=0) + 1
            name = f"{number}-{_slug(item['title'])}.md"
            (self.work / "issues" / name).write_text(
                f"# #{number} {item['title']}\n\nOpened by {BOT_NAME} for version {version}, "
                f"run {run_id}.\n\n{item.get('body', '')}\n")
            index.append({"number": number, "key": item["key"], "title": item["title"], "file": name,
                          "state": "open", "opened_for": version, "run_id": run_id,
                          "opened_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())})
            numbers.append(number)
        (self.work / "issues" / "index.json").write_text(json.dumps(index, indent=1) + "\n")
        return numbers

    def _close(self, numbers: list[int], version: str) -> None:
        index = self._index()
        for i in index:
            if i["number"] in numbers and i["state"] == "open":
                i.update(state="closed", closed_by_version=version,
                         closed_at=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
        (self.work / "issues" / "index.json").write_text(json.dumps(index, indent=1) + "\n")

    # ---- commits ----------------------------------------------------------------------------
    def commit(self, files: dict[str, str], message: str, *, issues: list[int], run_id: str | None,
               stage: str, close: bool = False, version: str = "", tag: str | None = None) -> str:
        """Write files (path -> text), commit as the bot with trailers, push; returns the commit sha."""
        for rel, text in files.items():
            path = self.work / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
        if close:
            self._close(issues, version)
        refs = ", ".join(f"#{n}" for n in issues) or "none"
        self._git("add", "-A")
        self._git("commit", "--allow-empty", "-m",
                  f"{message}\n\nRefs: {refs}\nHarness-Run: {run_id or 'n/a'}\nStage: {stage}")
        if tag:
            self._git("tag", "-f", tag)
        self._git("push", "origin", "main", *(["--force", f"refs/tags/{tag}"] if tag else []))
        return self._git("rev-parse", "HEAD")
