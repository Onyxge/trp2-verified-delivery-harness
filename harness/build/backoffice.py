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
from harness.models.llm import Claude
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
                 root: Path, var: Path):
        self.llm, self.fleet = llm, fleet
        self.discovery_model = discovery_model
        self.public_url = public_url.rstrip("/") if public_url else None
        self.root = root
        self.conversations = root / "conversations"
        self.products = var / "products"
        self.checks_root = var / "checks"          # outside every product working copy
        self.ledger = Ledger(root / "ledger")

    async def run_order(self, order: dict[str, Any], product_id: str, store: Store) -> None:
        world = order.get("world") or {}
        oid, key = order["order_id"], order["order_key"]
        if not str(world.get("mcp_url", "")).startswith("https://") or not world.get("factory_token"):
            store.set_order_state(key, "failed", note="order has no usable world (mcp_url/factory_token)")
            return
        change = order["kind"] == "change"
        previous = self.fleet.mold(product_id) if change else None
        if change and previous is None:
            store.set_order_state(key, "failed", note=f"change for {product_id}, which has no live version")
            return

        async with WorldClient(world["mcp_url"], world["factory_token"]) as factory:
            # discovering
            store.set_order_state(key, "discovering", stage="interview")
            t0 = time.time()
            mold, stats = await discover(self.llm, self.discovery_model, factory, order, product_id,
                                         self.conversations, previous_mold=previous)
            self.ledger.write(product_id, {"order_id": oid, "run_id": order.get("run_id"), "stage": "discover",
                                           "routed_to": self.discovery_model,
                                           "seconds": round(time.time() - t0, 1), **stats})

            # building: the product repository, an issue per new or changed rule, the build commit
            store.set_order_state(key, "building", stage="repository")
            t0, run_id = time.time(), order.get("run_id")
            version = _next_version(self.fleet.live_version(product_id)) if change else "1.0.0"
            vdir = self.products / product_id
            vdir.mkdir(parents=True, exist_ok=True)
            (vdir / f"mold-{version}.json").write_text(json.dumps(mold, indent=1))
            # one copy per run too, so a re-run of a scenario does not overwrite the earlier run's mold
            (vdir / f"mold-{version}.{(run_id or 'norun')[:8]}.json").write_text(json.dumps(mold, indent=1))
            repo = ProductRepo.from_env(product_id, self.root)
            created = repo.ensure()
            issues = repo.open_issues(
                [{"key": f"rule:{r.get('id')}:{_rule_digest(r)}",
                  "title": f"{r.get('id')}: {str(r.get('rule', ''))[:70]}",
                  "body": "Implement this rule (mold " + version + "):\n\n```json\n" + json.dumps(r, indent=1) + "\n```"}
                 for r in mold.get("rules", [])], run_id, version)
            build_sha = repo.commit({"mold.json": json.dumps(mold, indent=1) + "\n", "VERSION": version + "\n"},
                                    f"Build {version}: mold with {len(mold.get('rules', []))} rules",
                                    issues=issues, run_id=run_id, stage="build")
            self.ledger.write(product_id, {"order_id": oid, "run_id": run_id, "stage": "build", "version": version,
                                           "seconds": round(time.time() - t0, 2), "repo": str(repo.remote),
                                           "repo_created": created, "issues": issues, "commit": build_sha,
                                           "routed_to": "code (no model)"})

            # testing: the examiner writes checks outside the builders' reach; the gate runs them
            store.set_order_state(key, "testing", stage="gate")
            spec_path = write_checks(product_id, version, mold, self.checks_root)
            gate = run_gate(spec_path, mold, self.root / "app_kit" / "guards.py",
                            [repo.work, self.conversations / product_id])
            self.ledger.write(product_id, {
                "order_id": oid, "run_id": run_id, "stage": "gate", "version": version, "passed": gate["passed"],
                "seconds": gate["seconds"], "checks": f"{gate['checks_passed']}/{gate['checks_total']}",
                "planted_bugs_caught": f"{gate['bugs_caught']}/{gate['bugs_total']}", "leaks": gate["leaks"],
                "problems": gate["problems"], "checks_file": gate["checks_file"], "routed_to": "code (no model)"})
            if not gate["passed"]:
                store.set_order_state(key, "failed", note="gate: " + "; ".join(gate["problems"])[:400])
                return
            release_sha = repo.commit(
                {"RELEASE.json": json.dumps({"version": version, "run_id": run_id, "mold_sha256": gate["mold_sha256"],
                                             "gate": {k: gate[k] for k in ("checks_passed", "checks_total",
                                                                           "bugs_caught", "bugs_total", "ran_at")}},
                                            indent=1) + "\n"},
                f"Release {version}", issues=issues, run_id=run_id, stage="release", close=True,
                version=version, tag=f"v{version}")
            self.ledger.write(product_id, {"order_id": oid, "run_id": run_id, "stage": "release", "version": version,
                                           "commit": release_sha, "tag": f"v{version}", "issues_closed": issues})

            # deploying
            store.set_order_state(key, "deploying", stage="start version")
            self.fleet.deploy(product_id, version, mold, world, fresh=not change)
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
            self.ledger.write(product_id, {"order_id": oid, "run_id": run_id, "stage": "deploy", "version": version,
                                           "commit": release_sha, "world_answer": answer})
            store.set_order_state(key, "live", stage="serving", release=version)
            log.info("order %s live as %s %s", oid, product_id, version)

