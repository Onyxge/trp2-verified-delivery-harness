"""The back office: takes one order through its stages and records each in the ledger.

    new_product: discovering -> building -> testing -> deploying -> mark_build_complete -> live
    change:      discovering (with the current mold) -> building -> testing -> deploying
                 -> switch traffic -> report_change_live -> live

Stage by stage:
    discovering  harness/discovery: interview + mold (conversations/ holds the Q&A)
    building     harness/repo: the product repository (created by the harness's bot identity on the
                 first order), one issue per new or changed mold rule, a build commit with the mold.
                 The version is the mold + the harness-owned desk (app_kit), copied into the repo.
    testing      harness/examiner: checks written by code from the mold into var/checks/ (outside the
                 product working copy), run against the guard code (money checks x5), eight planted
                 bugs that must all be caught, and a canary search for leaks. Pass -> release commit
                 (tag v<version>, issues closed); fail -> the order fails and nothing is released.
    deploying    the fleet starts the version beside the old one, then switches traffic
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import time
from pathlib import Path
from typing import Any

from harness.deploy.fleet import Fleet
from harness.discovery.discover import discover
from harness.examiner.examiner import run_gate, write_checks
from harness.frontdoor.store import Store
from harness.guiderails.run_guard import RunGuard, RunStopped
from harness.models.llm import Claude
from harness.models.prices import estimate_usd, tokens
from harness.records.ledger import Ledger
from harness.repo.git_repo import ProductRepo
from harness.world.client import WorldClient

log = logging.getLogger("harness.backoffice")


def _rule_digest(rule: dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(rule, sort_keys=True).encode()).hexdigest()[:10]


def _next_version(current: str | None) -> str:
    if not current:
        return "1.0.0"
    major = int(current.split(".")[0])
    return f"{major + 1}.0.0"


class AgentBackOffice:
    def __init__(self, llm: Claude, fleet: Fleet, discovery_model: str, public_url: str | None,
                 root: Path, var: Path, guard: RunGuard | None = None):
        self.llm, self.fleet = llm, fleet
        self.discovery_model = discovery_model
        self.public_url = public_url.rstrip("/") if public_url else None
        self.root = root
        self.conversations = root / "conversations"
        self.products = var / "products"
        self.checks_root = var / "checks"          # outside every product working copy
        self.ledger = Ledger(root / "ledger")
        self.guard = guard

    def _record(self, product_id: str, base: dict[str, Any], stage: str, *, harness: str, model: str,
                usage: dict | None = None, seconds: float | None = None, outcome: str = "ok", **more: Any) -> None:
        """One ledger line per stage run: product, stage, harness, model, tokens, cost, time, outcome, commit."""
        self.ledger.write(product_id, {**base, "stage": stage, "harness": harness, "model": model,
                                       "tokens": tokens(usage), "cost_usd_est": estimate_usd(usage),
                                       "seconds": seconds, "outcome": outcome, **({"usage": usage} if usage else {}), **more})

    def _stopped(self, run_id: str | None, key: str, store: Store) -> bool:
        """The kill switch: when it is on for this run, the order stops where it is."""
        if self.guard is not None and self.guard.killed(run_id):
            store.set_order_state(key, "failed", note="stopped: the run's kill switch is on")
            return True
        return False

    async def run_order(self, order: dict[str, Any], product_id: str, store: Store) -> None:
        try:
            await self._run_order(order, product_id, store)
        except RunStopped as exc:
            store.set_order_state(order["order_key"], "failed", note=f"stopped: {exc}")

    async def _run_order(self, order: dict[str, Any], product_id: str, store: Store) -> None:
        world = order.get("world") or {}
        oid, key, run_id = order["order_id"], order["order_key"], order.get("run_id")
        base = {"order_id": oid, "run_id": run_id}
        if not str(world.get("mcp_url", "")).startswith("https://") or not world.get("factory_token"):
            store.set_order_state(key, "failed", note="order has no usable world (mcp_url/factory_token)")
            return
        change = order["kind"] == "change"
        previous = self.fleet.mold(product_id) if change else None
        if change and previous is None:
            store.set_order_state(key, "failed", note=f"change for {product_id}, which has no live version")
            return
        # one home (repository + checks) per product per run: a re-run of a scenario reuses its order
        # ids, and must not move the earlier run's tags or overwrite its gate records (finding B-6)
        home = f"{product_id}.{(run_id or 'norun')[:8]}"

        async with WorldClient(world["mcp_url"], world["factory_token"]) as factory:
            # discovering
            if self._stopped(run_id, key, store):
                return
            store.set_order_state(key, "discovering", stage="interview")
            t0 = time.time()
            mold, stats = await discover(self.llm, self.discovery_model, factory, order, product_id,
                                         self.conversations, previous_mold=previous)
            usage = stats.pop("usage", None)
            self._record(product_id, base, "discover", harness="harness/discovery (own agent loop)",
                         model=self.discovery_model, usage=usage, seconds=round(time.time() - t0, 1), **stats)

            # building: the product repository, an issue per new or changed rule, the build commit
            if self._stopped(run_id, key, store):
                return
            store.set_order_state(key, "building", stage="repository")
            t0 = time.time()
            version = _next_version(self.fleet.live_version(product_id)) if change else "1.0.0"
            vdir = self.products / product_id
            vdir.mkdir(parents=True, exist_ok=True)
            (vdir / f"mold-{version}.json").write_text(json.dumps(mold, indent=1))
            (vdir / f"mold-{version}.{(run_id or 'norun')[:8]}.json").write_text(json.dumps(mold, indent=1))
            repo = ProductRepo.from_env(home, self.root)
            issues_wanted = [{"key": f"rule:{r.get('id')}:{_rule_digest(r)}",
                              "title": f"{r.get('id')}: {str(r.get('rule', ''))[:70]}",
                              "body": "Implement this rule (mold " + version + "):\n\n```json\n" + json.dumps(r, indent=1) + "\n```"}
                             for r in mold.get("rules", [])]

            def build() -> tuple[bool, list[int], str]:   # git runs in a thread: live deliveries keep flowing
                created = repo.ensure()
                issues = repo.open_issues(issues_wanted, run_id, version)
                sha = repo.commit({"mold.json": json.dumps(mold, indent=1) + "\n", "VERSION": version + "\n"},
                                  f"Build {version}: mold with {len(mold.get('rules', []))} rules",
                                  issues=issues, run_id=run_id, stage="build")
                return created, issues, sha

            created, issues, build_sha = await asyncio.to_thread(build)
            self._record(product_id, base, "build", harness="harness/repo (code)", model="none",
                         seconds=round(time.time() - t0, 2), version=version, repo=str(repo.remote),
                         repo_created=created, issues=issues, commit=build_sha)

            # testing: the examiner writes checks outside the builders' reach; the gate runs them
            if self._stopped(run_id, key, store):
                return
            store.set_order_state(key, "testing", stage="gate")
            gate = await asyncio.to_thread(
                lambda: run_gate(write_checks(home, version, mold, self.checks_root), mold,
                                 self.root / "app_kit" / "guards.py", [repo.work, self.conversations / product_id]))
            self._record(product_id, base, "gate", harness="harness/examiner (code)", model="none",
                         seconds=gate["seconds"], outcome="passed" if gate["passed"] else "failed", version=version,
                         checks=f"{gate['checks_passed']}/{gate['checks_total']}",
                         planted_bugs_caught=f"{gate['bugs_caught']}/{gate['bugs_total']}", leaks=gate["leaks"],
                         problems=gate["problems"], checks_file=gate["checks_file"],
                         behaviour_only_rules=gate["behaviour_only_rules"], commit=build_sha)
            if not gate["passed"]:
                store.set_order_state(key, "failed", note="gate: " + "; ".join(gate["problems"])[:400])
                return
            t0 = time.time()
            release_sha = await asyncio.to_thread(lambda: repo.commit(
                {"RELEASE.json": json.dumps({"version": version, "run_id": run_id, "mold_sha256": gate["mold_sha256"],
                                             "gate": {k: gate[k] for k in ("checks_passed", "checks_total",
                                                                           "bugs_caught", "bugs_total", "ran_at")}},
                                            indent=1) + "\n"},
                f"Release {version}", issues=issues, run_id=run_id, stage="release", close=True,
                version=version, tag=f"v{version}"))
            self._record(product_id, base, "release", harness="harness/repo (code)", model="none",
                         seconds=round(time.time() - t0, 2), version=version, commit=release_sha,
                         tag=f"v{version}", issues_closed=issues)

            # deploying: start beside the old version, switch only when the new one is healthy
            if self._stopped(run_id, key, store):
                return
            store.set_order_state(key, "deploying", stage="start version")
            t0 = time.time()
            self.fleet.deploy(product_id, version, mold, world, fresh=not change)
            health = await self.fleet.health(product_id, version)
            if not health["healthy"]:
                self._record(product_id, base, "deploy", harness="harness/deploy (code)", model="none",
                             seconds=round(time.time() - t0, 2), outcome="unhealthy", version=version,
                             commit=release_sha, health=health)
                store.set_order_state(key, "failed", note=f"version {version} is not healthy: {health.get('error')}")
                return
            self.fleet.switch(product_id, version)
            if change:
                answer = await factory.call("report_change_live",
                                            {"order_id": oid, "version": version, "commit_sha": release_sha})
            else:
                release: dict[str, Any] = {"version": version, "product_id": product_id, "commit_sha": release_sha,
                                           "notes": f"mold with {len(mold.get('rules', []))} rules; desk on app_kit; "
                                                    f"gate {gate['checks_passed']}/{gate['checks_total']} checks, "
                                                    f"{gate['bugs_caught']}/{gate['bugs_total']} planted bugs caught"}
                if self.public_url:
                    release["webhook_url"] = f"{self.public_url}/apps/{product_id}/webhook"
                    release["endpoints"] = {"health": f"{self.public_url}/health"}
                answer = await factory.call("mark_build_complete", {"order_id": oid, "release": release})
            self._record(product_id, base, "deploy", harness="harness/deploy (code)", model="none",
                         seconds=round(time.time() - t0, 2), version=version, commit=release_sha,
                         health=health, world_answer=answer)
            store.set_order_state(key, "live", stage="serving", release=version)
            log.info("order %s live as %s %s", oid, product_id, version)
