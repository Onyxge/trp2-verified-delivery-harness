"""Generate the graded records from what the harness wrote while it ran. Nothing here is typed by hand.

    uv run python scripts/records.py

Reads:  var/state/frontdoor.sqlite (orders, deliveries), ledger/*.jsonl, var/logs/harness.log
        (per-delivery model usage before 19 Dec, when the ledger did not yet hold it),
        var/products/ (molds), var/checks/ (checks and gate records), var/remote/ (product repos),
        harness/models/prices.json, records/openrouter_key_usage.json
Writes: deliveries/<run_id>.jsonl + deliveries/README.md, RELEASES.md, RESULTS.md,
        conversations/<product>/molds/, records/gates/, records/repos/

Costs are ESTIMATES: token counts x list price (prices.json). The one billed figure we have is
OpenRouter's own usage for the key, compared with the estimate in RESULTS.md.
"""

from __future__ import annotations

import ast
import json
import re
import shutil
import sqlite3
import statistics
import subprocess
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "var/state/frontdoor.sqlite"
LOG = ROOT / "var/logs/harness.log"
PRICES = json.loads((ROOT / "harness/models/prices.json").read_text())


def iso(ts: float | None) -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime(ts)) if ts else "—"


def cost(usage: dict[str, Any] | None) -> float:
    total = 0.0
    for model, u in (usage or {}).items():
        if model.endswith(PRICES["free_suffix"]):
            continue
        p = PRICES["per_million_usd"].get(model)
        if p:
            total += u.get("input_tokens", 0) / 1e6 * p["input"] + u.get("output_tokens", 0) / 1e6 * p["output"]
    return total


def add_usage(into: dict, usage: dict | None) -> None:
    for model, u in (usage or {}).items():
        b = into.setdefault(model, {"calls": 0, "input_tokens": 0, "output_tokens": 0})
        for k in b:
            b[k] += int(u.get(k, 0))


def models_of(usage: dict | None) -> str:
    return ", ".join(sorted(usage)) if usage else "—"


def fmt_usage(u: dict) -> tuple[int, int, int]:
    return (sum(v["calls"] for v in u.values()), sum(v["input_tokens"] for v in u.values()),
            sum(v["output_tokens"] for v in u.values()))


# ---- load ---------------------------------------------------------------------------------------------
def load() -> dict[str, Any]:
    db = sqlite3.connect(DB)
    db.row_factory = sqlite3.Row
    orders = [dict(r) for r in db.execute("SELECT * FROM orders ORDER BY created_at")]
    deliveries = [dict(r) for r in db.execute("SELECT * FROM deliveries ORDER BY received_at")]
    ledger = []
    for f in sorted((ROOT / "ledger").glob("*.jsonl")):
        for line in f.read_text().splitlines():
            if line.strip():
                ledger.append({"product": f.stem, **json.loads(line)})
    # per-delivery usage from the log (before the ledger held it): "delivery <rid> on <product> <version> used {...}"
    log_usage: dict[tuple[str, str], list[dict]] = defaultdict(list)
    pat = re.compile(r"^(\S+ \S+) INFO app_kit\.desk delivery (\S+) on (\S+) (\S+) used (\{.*\})$")
    for line in LOG.read_text(errors="ignore").splitlines() if LOG.exists() else []:
        m = pat.match(line)
        if m:
            when = time.mktime(time.strptime(m.group(1).split(",")[0], "%Y-%m-%d %H:%M:%S"))  # log is in this Mac's local time
            log_usage[(m.group(3), m.group(2))].append({"at_local": when, "version": m.group(4),
                                                         "usage": ast.literal_eval(m.group(5))})
    return {"orders": orders, "deliveries": deliveries, "ledger": ledger, "log_usage": log_usage}


def run_of(order_id: str, at: float, orders: list[dict]) -> str | None:
    """The run an untagged ledger row belongs to: the order with that id open at that time."""
    best = [o for o in orders if o["order_id"] == order_id and o["created_at"] - 5 <= at]
    return max(best, key=lambda o: o["created_at"])["run_id"] if best else None


# ---- deliveries/ -------------------------------------------------------------------------------------------
def write_deliveries(data: dict[str, Any]) -> dict[str, list[dict]]:
    out_dir = ROOT / "deliveries"
    out_dir.mkdir(exist_ok=True)
    ledger_usage = {(r["product"], r.get("request_id")): r for r in data["ledger"] if r.get("stage") == "deliver"}
    by_run: dict[str, list[dict]] = defaultdict(list)
    for d in data["deliveries"]:
        answer = json.loads(d["answer_json"] or "{}")
        final = json.loads(d["final_json"]) if d.get("final_json") else None
        usage, src = None, None
        lu = ledger_usage.get((d["product_id"], d["request_id"]))
        if lu:
            usage, src = lu.get("usage"), "ledger"
        else:
            cands = data["log_usage"].get((d["product_id"], d["request_id"]), [])
            # the log line of this run: the first one after the request arrived (mktime made it an epoch time)
            cands = [c for c in cands if c["at_local"] >= d["received_at"] - 5]
            if cands:
                usage, src = min(cands, key=lambda c: c["at_local"])["usage"], "harness.log"
        row = {
            "request_id": d["request_id"], "run_id": d["run_id"], "product_id": d["product_id"], "kind": d["kind"],
            "virtual_now": d["virtual_now"], "received_at": iso(d["received_at"]), "answered_at": iso(d["answered_at"]),
            "answer_seconds": round(d["answered_at"] - d["received_at"], 2),
            "status": answer.get("status"), "served_by_version": answer.get("served_by_version") or d.get("version"),
            "final_status": (final or {}).get("status"), "final_served_by_version": (final or {}).get("served_by_version"),
            "worked_late": bool(final), "model_usage": usage, "usage_source": src,
            "estimated_cost_usd": round(cost(usage), 6) if usage else None,
        }
        by_run[d["run_id"] or "unknown"].append(row)
    for run_id, rows in by_run.items():
        (out_dir / f"{run_id}.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))

    products = {o["run_id"]: o["product_id"] for o in data["orders"]}
    lines = ["# deliveries/", "", "Generated by `scripts/records.py` from `var/state/frontdoor.sqlite`. One file per Sim Hours run; "
             "one line per delivery the harness served: its request id, the version that served it, its status and its times.", "",
             "`status` is the first answer Sim Hours received. `final_status` is set only where an operator re-worked a delivery "
             "after a model outage (`scripts/redeliver_failed.py`, P-012); Sim Hours scored the first answer, and the world's "
             "final state. `served_by_version` is null for `rejected` answers: no version ran.", "",
             "| Run | Product | Deliveries | handled | deferred | rejected | worked late |", "|---|---|---|---|---|---|---|"]
    for run_id, rows in sorted(by_run.items(), key=lambda kv: kv[1][0]["received_at"]):
        c = defaultdict(int)
        for r in rows:
            c[r["status"]] += 1
        lines.append(f"| `{run_id}` | {products.get(run_id, rows[0]['product_id'])} | {len(rows)} | {c['handled']} | "
                     f"{c['deferred']} | {c['rejected']} | {sum(r['worked_late'] for r in rows)} |")
    (out_dir / "README.md").write_text("\n".join(lines) + "\n")
    return by_run


# ---- molds, gates, product repositories ---------------------------------------------------------------------
def copy_evidence() -> list[dict[str, Any]]:
    for vdir in sorted((ROOT / "var/products").glob("*")):
        dest = ROOT / "conversations" / vdir.name / "molds"
        dest.mkdir(parents=True, exist_ok=True)
        for mold in vdir.glob("mold-*.json"):
            shutil.copy2(mold, dest / mold.name)
    gates = []
    for gate in sorted((ROOT / "var/checks").glob("*/*/gate.json")):
        dest = ROOT / "records/gates" / gate.parent.parent.name / gate.parent.name
        dest.mkdir(parents=True, exist_ok=True)
        shutil.copy2(gate, dest / "gate.json")
        shutil.copy2(gate.parent / "checks.json", dest / "checks.json")
        gates.append(json.loads(gate.read_text()))
    for remote in sorted((ROOT / "var/remote").glob("*.git")):
        dest = ROOT / "records/repos" / remote.stem
        dest.mkdir(parents=True, exist_ok=True)
        log = subprocess.run(["git", "--git-dir", str(remote), "log", "--format=%H%n%an <%ae>%n%aI%n%B%n----", "main"],
                             capture_output=True, text=True).stdout
        (dest / "git-log.txt").write_text(log)
        index = subprocess.run(["git", "--git-dir", str(remote), "show", "main:issues/index.json"],
                               capture_output=True, text=True).stdout
        (dest / "issues.json").write_text(index or "[]\n")
    return gates


# ---- RELEASES.md ----------------------------------------------------------------------------------------------
def write_releases(data: dict[str, Any]) -> list[dict]:
    releases = []
    gates = {(r["product"], r.get("version"), r.get("order_id")): r for r in data["ledger"] if r.get("stage") == "gate"}
    for r in data["ledger"]:
        if r.get("stage") != "deploy":
            continue
        run_id = r.get("run_id") or run_of(r["order_id"], r["at"], data["orders"])
        g = gates.get((r["product"], r.get("version"), r["order_id"]), {})
        releases.append({"product": r["product"], "version": r["version"], "order_id": r["order_id"], "run_id": run_id,
                         "at": r["at"], "commit": r.get("commit"),
                         "gate": g.get("checks") or ("mold checks only" if g.get("passed") else "—"),
                         "bugs": g.get("planted_bugs_caught", "—")})
    lines = ["# Releases", "", "Generated by `scripts/records.py` from `ledger/` (stage `deploy`, `gate`, `release`). "
             "Each row is one version the harness released to Sim Hours.", "",
             "| Product | Version | Released (UTC) | Sim Hours run | Order | Commit (product repo) | Gate checks | Planted bugs caught |",
             "|---|---|---|---|---|---|---|---|"]
    for rel in releases:
        commit = f"`{rel['commit'][:12]}`" if rel["commit"] else "none: released before the product-repository stage existed (CLAIMS.md, gap G1)"
        lines.append(f"| {rel['product']} | {rel['version']} | {iso(rel['at'])} | `{rel['run_id']}` | {rel['order_id']} | "
                     f"{commit} | {rel['gate']} | {rel['bugs']} |")
    lines += ["", "A commit is in the product's repository (`var/remote/<product>.git`, made by `verified-delivery-harness[bot]`); "
              "its log and issues are copied to `records/repos/<product>/`. The full commit hashes are in `ledger/`."]
    (ROOT / "RELEASES.md").write_text("\n".join(lines) + "\n")
    return releases


# ---- RESULTS.md ------------------------------------------------------------------------------------------------
def write_results(data: dict[str, Any], by_run: dict[str, list[dict]], releases: list[dict]) -> None:
    L = ["# Results", "", "Generated by `scripts/records.py` from `ledger/`, `deliveries/` and the Sim Hours order records "
         "in `var/state/frontdoor.sqlite`. **Costs are estimates**: token counts × list price (`harness/models/prices.json`); "
         "free models cost $0. The one billed figure is compared at the end.", ""]

    # per stage
    stages: dict[str, dict] = defaultdict(lambda: {"runs": 0, "seconds": 0.0, "usage": {}, "routed": set()})
    for r in data["ledger"]:
        st = r.get("stage")
        if st in (None, "deliver"):
            continue
        s = stages[st]
        s["runs"] += 1
        s["seconds"] += float(r.get("seconds") or 0)
        add_usage(s["usage"], r.get("usage"))
        s["routed"].add(r.get("routed_to") or (models_of(r.get("usage")) if r.get("usage") else "code (no model)"))
    L += ["## Per stage", "", "| Stage | Runs | Total time (s) | Mean (s) | Model calls | Input tokens | Output tokens | Est. cost (USD) | Routed to |",
          "|---|---|---|---|---|---|---|---|---|"]
    for st in ("discover", "build", "gate", "release", "deploy"):
        if st in stages:
            s = stages[st]
            calls, tin, tout = fmt_usage(s["usage"])
            L.append(f"| {st} | {s['runs']} | {s['seconds']:.1f} | {s['seconds'] / s['runs']:.1f} | {calls} | {tin:,} | {tout:,} | "
                     f"{cost(s['usage']):.4f} | {', '.join(sorted(s['routed']))} |")
    L += ["", "`deploy` time is not timed separately; it is part of the order's time to live below.", ""]

    # per order and per accepted change
    L += ["## Per order (time from `submit_order` to live)", "",
          "| Run | Order | Kind | Product | State | Questions | Time to live (s) | Est. discovery cost (USD) |", "|---|---|---|---|---|---|---|---|"]
    for o in data["orders"]:
        if not o["run_id"] or o["run_id"].startswith("check-run"):
            continue
        disc = [r for r in data["ledger"] if r.get("stage") == "discover" and r.get("order_id") == o["order_id"]
                and (r.get("run_id") or run_of(r["order_id"], r["at"], data["orders"])) == o["run_id"]]
        dep = [r for r in releases if r["order_id"] == o["order_id"] and r["run_id"] == o["run_id"]]
        u: dict = {}
        for r in disc:
            add_usage(u, r.get("usage"))
        ttl = f"{dep[0]['at'] - o['created_at']:.0f}" if dep else "—"
        L.append(f"| `{o['run_id'][:8]}` | {o['order_id']} | {o['kind']} | {o['product_id']} | {o['state']} | "
                 f"{sum(int(r.get('questions') or 0) for r in disc)} | {ttl} | {cost(u):.4f} |")
    changes = [o for o in data["orders"] if o["kind"] == "change" and o["state"] == "live" and not o["run_id"].startswith("check-run")]
    L += ["", f"Accepted changes (change orders that went live): {len(changes)}. Their rows are the `change` rows above.", ""]

    # per delivery, per run
    L += ["## Per delivery", "", "| Run | Product | Deliveries | handled / deferred / rejected | Mean answer (s) | p95 answer (s) | "
          "With usage | Est. cost (USD) | Est. cost per delivery | Desk model |", "|---|---|---|---|---|---|---|---|---|---|"]
    for run_id, rows in sorted(by_run.items(), key=lambda kv: kv[1][0]["received_at"]):
        secs = sorted(r["answer_seconds"] for r in rows)
        p95 = secs[min(len(secs) - 1, int(0.95 * len(secs)))]
        with_u = [r for r in rows if r["model_usage"]]
        total = sum(r["estimated_cost_usd"] or 0 for r in with_u)
        models = sorted({m for r in with_u for m in r["model_usage"]})
        c = defaultdict(int)
        for r in rows:
            c[r["status"]] += 1
        L.append(f"| `{run_id[:8]}` | {rows[0]['product_id']} | {len(rows)} | {c['handled']} / {c['deferred']} / {c['rejected']} | "
                 f"{statistics.mean(secs):.1f} | {p95:.1f} | {len(with_u)} | {total:.4f} | "
                 f"{(total / len(with_u)) if with_u else 0:.4f} | {', '.join(models) or '—'} |")
    L += ["", "`With usage` counts deliveries whose model usage is on record (ledger, or the harness log before 19 Dec). "
          "Rejected deliveries made no successful model call.", ""]

    # routing changes
    groups: dict[str, list[dict]] = defaultdict(list)
    for rows in by_run.values():
        for r in rows:
            if r["model_usage"]:
                key = ("free models" if all(m.endswith(":free") for m in r["model_usage"])
                       else "Sonnet 5.5 via OpenRouter" if any(m.startswith("anthropic/") for m in r["model_usage"])
                       else "Sonnet 5.5 via the Anthropic API")
                groups[key].append(r)
    L += ["## Routing changes, with reason and measured effect", "",
          "| Change | When | Reason | Decision |", "|---|---|---|---|",
          "| Discovery and desk on Claude Sonnet 5.5 (Anthropic API) | 16 Dec | Strongest model for the first full run | D-028 |",
          "| Same model through OpenRouter's Anthropic-compatible endpoint | 16 Dec 15:20 UTC | The Anthropic key hit its account usage limit mid-run (P-012) | D-031 |",
          "| Desk → `nvidia/nemotron-3-ultra-550b-a55b:free`, discovery → `z-ai/glm-5.3:free` | 16 Dec 19:25 UTC | The OpenRouter key hit its $5 cap (P-015) | D-032 |",
          "| Fallback chain for rate-limited free models | 19 Dec 11:20 UTC | Two contract-check runs failed: GLM 5.3 free was rate-limited upstream (P-019) | D-036 |",
          "", "Measured on the deliveries each route served (from `deliveries/`):", "",
          "| Route | Deliveries with usage | handled | deferred | Mean answer (s) | Mean model calls | Est. cost per delivery (USD) |",
          "|---|---|---|---|---|---|---|"]
    for key in ("Sonnet 5.5 via the Anthropic API", "Sonnet 5.5 via OpenRouter", "free models"):
        rows = groups.get(key, [])
        if not rows:
            L.append(f"| {key} | 0 | — | — | — | — | — |")
            continue
        calls = statistics.mean(sum(v["calls"] for v in r["model_usage"].values()) for r in rows)
        L.append(f"| {key} | {len(rows)} | {sum(r['status'] == 'handled' for r in rows)} | {sum(r['status'] == 'deferred' for r in rows)} | "
                 f"{statistics.mean(r['answer_seconds'] for r in rows):.1f} | {calls:.1f} | "
                 f"{statistics.mean(r['estimated_cost_usd'] or 0 for r in rows):.4f} |")
    L += ["", "Effect on outcomes is read from the Sim Hours debriefs (CLAIMS.md cites them); this table shows cost and speed only.", ""]

    # reconciliation
    key_file = ROOT / "records/openrouter_key_usage.json"
    if key_file.exists():
        billed = json.loads(key_file.read_text())["data"]["usage"]
        est = sum(cost({m: u}) for r in data["ledger"] for m, u in (r.get("usage") or {}).items() if m.startswith("anthropic/"))
        est += sum(r["estimated_cost_usd"] or 0 for rows in by_run.values() for r in rows
                   if r["model_usage"] and r["usage_source"] == "harness.log" and any(m.startswith("anthropic/") for m in r["model_usage"]))
        L += ["## Estimate against the bill", "",
              f"OpenRouter reports **${billed:.2f}** used on the key (`records/openrouter_key_usage.json`). Our token-count estimate for "
              f"the Sonnet calls routed through OpenRouter that are on record is **${est:.2f}**. The gap is calls we did not record "
              "per delivery: deliveries re-worked by `scripts/redeliver_failed.py` and calls that failed mid-delivery (P-012, P-015). "
              "The Anthropic API calls (before 15:20 UTC on 16 Dec) are estimates only; their bill was not available to us.", ""]
    (ROOT / "RESULTS.md").write_text("\n".join(L) + "\n")


def main() -> None:
    data = load()
    by_run = write_deliveries(data)
    copy_evidence()
    releases = write_releases(data)
    write_results(data, by_run, releases)
    print(f"deliveries: {sum(len(v) for v in by_run.values())} in {len(by_run)} runs; releases: {len(releases)}")


if __name__ == "__main__":
    main()
