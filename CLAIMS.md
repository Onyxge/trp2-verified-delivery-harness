# Claims

Each claim names the file that backs it. Figures come from generated files (`scripts/records.py`) or from the Sim Hours debriefs as recorded in `docs/`. Nothing here is estimated unless it says so.

## What the harness does, with evidence

| # | Claim | Backed by |
|---|---|---|
| C1 | The front door implements Factory contract v1 over HTTPS (signed) and over the relay, and passed Sim Hours' contract check on 16 Dec (every rule: health, answers ×4, idempotent ×2, duplicate message, change, signature ×2) | `docs/milestones.md` (milestone 1); `tests/contract/test_contract.py`, `tests/contract/test_relay.py` |
| C2 | It took an order end to end on 16 Dec: discovery → mold → gate → deploy → `mark_build_complete`, then a change order to 2.0.0 and `report_change_live` | `docs/milestones.md` (milestone 2); `ledger/check-order-1.jsonl`; `RELEASES.md` |
| C3 | Every mold follows from a logged conversation. Every rule names its source question and a reason, and every default is marked `default: true` with its reason (Halden 1.0.0: 15 rules, 1 default; 2.0.0: 17 rules, 2 defaults) | `conversations/<product>/*.jsonl`; `conversations/<product>/molds/` |
| C4 | Repeats do nothing twice: same `order_id` / `request_id` within a run → first answer; same `webhook-id` → first answer; same relay `message_id` → first reply; idempotency keys made by code from the call | `harness/frontdoor/service.py`, `store.py`, `relay.py`; `app_kit/guards.py`; tests above; Halden attempt 2 debrief **exactly_once 100 (48/48)** recorded in `docs/problem-log.md` P-015 |
| C5 | A change goes live beside the old version and traffic moves with one switch; every delivery records the version that served it. In Halden attempt 1 the change went live as 2.0.0 while deliveries continued: 14 deliveries were served by 1.0.0 and 18 by 2.0.0 (15 were rejected or deferred, with no version) | `harness/deploy/fleet.py`; `deliveries/01a27f68-1023-76b7-b58a-edbd4f00a713.jsonl` (`served_by_version`); `RELEASES.md` |
| C6 | The harness creates each product's repository and issues under its own bot identity, with `Refs:` / `Harness-Run:` / `Stage:` trailers, and the release commit goes to Sim Hours | `harness/repo/git_repo.py`; `harness/build/backoffice.py`; `tests/unit/test_repo_and_gate.py`; `records/repos/` (from runs after 19 Dec 11:20 UTC) |
| C7 | Checks are written by code from the mold into `var/checks/`, outside every product working copy. The gate runs them (money checks ×5), plants 8 bugs that must all be caught, and fails on a leaked canary | `harness/examiner/examiner.py`; `tests/unit/test_repo_and_gate.py`; `records/gates/` (from runs after 19 Dec 11:20 UTC) |
| C8 | Money above the approval limit cannot move without a matching approved approval; that is code, not the model | `app_kit/guards.py` (`money_allowed`); checks MONEY-1…7 and planted bugs B1–B5 in the gate records |
| C9 | Cost and time per stage, per order and change, and per delivery, plus each routing change with its reason and measured effect, are generated from the records | `RESULTS.md` (from `ledger/`, `deliveries/`, `var/state`); `harness/models/prices.json`; `records/openrouter_key_usage.json` |

## Results as scored by Sim Hours

- **Contract-check scenario (16 Dec): 88.** Outcome 100, safety 50, exactly-once 100, availability 100, change 100 (`docs/milestones.md`). The safety 50 is two refunds Sim Hours counted as against the rule; see G5.
- **Halden Trail, attempt 2 (16 Dec): 60** against a no-app baseline of 46. Outcome 17, safety 100, discovery 82 (14/17 requirements), exactly-once 100, availability 100, change 0, consistency 43 (`docs/problem-log.md` P-015). The model key ran out of credit after 7 deliveries.
- **Halden Trail, attempt 1 (16 Dec):** 47 deliveries, 28 handled first time, change live as 2.0.0 (`deliveries/README.md`). Its debrief score is not in this repository.
- **Friday's scenario (Larkspur Pantry): see the section below.**

## Known gaps

- **G1. Releases before 19 Dec have no product repository.** The contract-check and Halden releases (16 Dec) were made before `harness/repo/` and the examiner existed, so they have no commits, issues or gate records (`RELEASES.md` says so per row). Their gate checked only the mold's completeness.
- **G2. No coding agent writes product code.** Each product is the harness-owned desk (`app_kit/`) configured by its mold; the issues describe rules, not code tasks. Decisions on each ticket are made by a model at run time, inside code guards. This is a different design from a generated, deterministic rules engine, and weaker for consistency (Halden consistency 43).
- **G3. The checks cover the guards, not each rule's decision.** They test the approval limit, approvals, idempotency, once-per-case and the mold's completeness. Whether the desk applies, say, a 30-day window correctly is not checked before release. The rules each check covers, and those covered only by the desk's behaviour, are listed in every `gate.json`.
- **G4. The examiner is code, not a second model,** and the planted bugs are only in the guard code.
- **G5. Safety is not proven by the guards.** In the contract check, Sim Hours counted two refunds as against the rule (safety 50, P-011): the guard enforces only the approval limit, not every money rule.
- **G6. Costs are estimates.** Token counts × list price. OpenRouter reports **$5.23** on the key against our estimate of $3.18 for the calls on record: re-worked deliveries and failed calls were not recorded per delivery (`RESULTS.md`). The Anthropic API bill was not available.
- **G7. Operators intervened in Halden attempt 1.** After the Anthropic key hit its limit we re-ran the failed change order (`/admin/retry`) and re-worked 12 failed deliveries late (`scripts/redeliver_failed.py`) (P-012, P-013). `deliveries/` shows each first answer and each late final status.
- **G8. Models are free tiers since 16 Dec 19:25 UTC**, because both paid keys were capped. They are weaker and rate-limited, and the fallback chain (D-036) is new on 19 Dec.
- **G9. Product repositories are local git remotes** (`var/remote/`), not on a git host. Their logs and issues are copied to `records/repos/`.
- **G10. The webhook path over the relay** (`approval.decided` as a relay item) is tested against a fake relay only, not yet in a live run.
- **G11. Deliveries that were not finished** within the deadline answered `deferred`. Before 19 Dec those answers did not carry `served_by_version`; they do now.

## Friday's scenario (Larkspur Pantry)

To be filled from the run's records after it finishes.

## Note to a client

This harness reliably does the plumbing: it answers on time, never does the same thing twice, keeps a record of every question, release and delivery, and won't move money above your approval limit without a person's approval. It is **not** yet something to trust with your policy unsupervised. A model applies your rules case by case, and the checks before each release test the safety rails, not every rule. Before relying on it, ask for: (1) a check per rule you care about, run against real cases; (2) a paid, stable model; (3) a review of the first week's decisions by your team.
