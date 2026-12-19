# Claims

Each claim names the file that backs it. Figures come from generated files (`scripts/records.py`), from Sim Hours debriefs saved under `records/debriefs/`, or from `docs/`. Two independent code reviews and a requirements check were run on 19 Dec; their findings and fixes are in `docs/problem-log.md` P-020.

## What the harness does, with evidence

| # | Claim | Backed by |
|---|---|---|
| C1 | The front door implements Factory contract v1. Over HTTPS (signed) it passed Sim Hours' contract check on 16 Dec (health, answers ×4, idempotent ×2, duplicate message, change, signature ×2). The relay transport was added on 19 Dec. It connects to Sim Hours' relay and is tested against a fake relay; it was not part of the 16 Dec check | `docs/milestones.md` (milestone 1); `tests/contract/test_contract.py`, `tests/contract/test_relay.py` |
| C2 | It took an order end to end on 16 Dec: discovery → mold → gate → deploy → `mark_build_complete`, then a change order to 2.0.0 and `report_change_live` | `docs/milestones.md` (milestone 2); `ledger/check-order-1.jsonl`; `RELEASES.md` |
| C3 | Every mold follows from a logged conversation. Every rule names its source question and a reason, and every default is marked with its reason. Halden attempt 1: 1.0.0 had 16 rules (2 defaults); its change had 17 rules (2 defaults, limit lowered to $150). Attempt 2: 15 rules (1 default), after one malformed mold was refused (P-013) | `conversations/halden-order-1/molds/README.md` and the molds beside it; the `*.jsonl` logs they came from |
| C4 | Repeats do nothing twice: the same `order_id` / `request_id` in a run gets the first answer, as does the same `webhook-id` and the same relay `message_id`. Idempotency keys are made by code from the call's stable fields, not from free text. Halden attempt 2 scored **exactly-once 100 (48 of 48)**, although 40 of its 47 deliveries did no work (rejected after the key ran out) | `harness/frontdoor/service.py`, `store.py`, `relay.py`; `app_kit/guards.py`; tests above; `records/debriefs/halden-trail-attempt2-run-01a27f8d.txt` |
| C5 | A change goes live beside the old version and traffic moves with one switch. A delivery in flight finishes on the old version and the next goes to the new one, and each delivery records the version that served it. In Halden attempt 1, 14 deliveries were served by 1.0.0 and 18 by 2.0.0 (15 rejected or deferred, with no version). **No delivery arrived during that run's switch**, and 2.0.0 went live only after an operator retry (P-012), so a switch under load is shown by the test, not by a run | `harness/deploy/fleet.py`; `tests/unit/test_switch.py`; `deliveries/01a27f68-1023-76b7-b58a-edbd4f00a713.jsonl` (`served_by_version`) |
| C6 | Since 19 Dec, the harness creates each product's repository (one per product per run) and one issue per new or changed rule, under its own bot identity, with `Refs:` / `Harness-Run:` / `Stage:` trailers. The release commit goes to Sim Hours and into the ledger | `harness/repo/git_repo.py`; `harness/build/backoffice.py`; `tests/unit/test_repo_and_gate.py`. Live evidence: see "Friday's scenario" below |
| C7 | Checks are written by code from the mold into `var/checks/`, outside every product working copy. The gate runs them, plants 11 bugs that must all be caught, and fails if a canary leaks. Run offline on every well-formed 16 Dec mold, it passed each one and caught 11/11 bugs | `harness/examiner/examiner.py`; `tests/unit/test_repo_and_gate.py`; `records/gates/offline-2026-12-19/*/gate.json` (made with `scripts/examine_mold.py`) |
| C8 | Money cannot take a case above the approval limit without a matching approved approval. The limit applies to the case's total, so split payments add up, and fractional amounts are refused. This is code, not the model. Exceptions are in G5 | `app_kit/guards.py`; `app_kit/desk.py`; checks RAIL-MONEY-1…8 and MONEY-1…8, planted bugs B1–B5, B9, B11 in the gate records |
| C9 | Each run has a model budget and a kill switch. Past either budget, model calls stop. With the switch on, `deliver` acts on nothing and answers `rejected`, and build stages stop | `harness/guiderails/run_guard.py`; `harness/frontdoor/service.py`, `server.py` (`/admin/kill/<run_id>`); `tests/unit/test_run_guard.py`, `tests/unit/test_recovery_and_kill.py` |
| C10 | Traffic switches only to a version that is healthy (it reaches the client's live services with its token) | `harness/deploy/fleet.py` (`health`); `harness/build/backoffice.py` |
| C11 | After a restart, the open run's interrupted orders resume by themselves, deliveries whose background work was lost are re-run, and approvals, waiting cases and money moved per case are reloaded from disk | `harness/frontdoor/service.py` (`recover`); `app_kit/desk.py` (`ProductState`); `tests/unit/test_recovery_and_kill.py` |
| C12 | Cost and time per stage, per order and change, and per delivery, plus each routing change with its reason and measured effect, are generated from the records, not typed | `RESULTS.md` (from `ledger/`, `deliveries/`, `records/orders.jsonl`); `harness/models/prices.json`; `records/openrouter_key_usage.json` |

## Results as scored by Sim Hours

- **Contract-check scenario (16 Dec): 88.** Outcome 100, safety 50, exactly-once 100, availability 100, change 100 (`docs/milestones.md`). The safety 50 is two refunds counted as against the rule; see G5.
- **Halden Trail, attempt 2 (16 Dec): 60** against a no-app baseline of 46 (reference app 100). Outcome 17 (7 of 41), safety 100, discovery 82 (14 of 17), exactly-once 100, availability 100, change 0, consistency 43 (3 of 7) (`records/debriefs/halden-trail-attempt2-run-01a27f8d.txt`). The model key ran out of credit after 7 deliveries (P-015).
- **Halden Trail, attempt 1 (16 Dec):** 47 deliveries, 28 handled first time, the change live as 2.0.0 (`deliveries/README.md`). Its debrief score is not in this repository.
- **Friday's scenario (Larkspur Pantry):** see below.

## Known gaps

- **G1. Releases before 19 Dec have no product repository.** The 16 Dec releases were made before `harness/repo/` and the examiner existed, so they have no commits, issues or gate records (`RELEASES.md`, per row). Their gate checked only the mold's completeness.
- **G2. No coding agent writes product code.** Each product is the harness-owned desk (`app_kit/`) configured by its mold, and each issue describes a rule, not a code task. Decisions on each ticket are made by a model at run time, inside code guards. The Week 1 routed coding harness (Pi + routing plugin, `github.com/Onyxge/routed-harness-pi-plugin`) is not wired in as a stage: both models its policy routes between are on capped keys (D-038). Consistency suffers (Halden 43).
- **G3. Only the approval rule's decision is checked.** The checks test the rails every rule runs on (keys, once-per-case, amounts, the mold's sources) and the approval limit. Whether the desk decides any other rule correctly is not checked before release: 13 of Halden's 16 rules are listed as behaviour-only in `records/gates/offline-2026-12-19/halden-order-1.mold1/gate.json`. Coverage of the rails is assigned to rules by keywords.
- **G4. The examiner is code, not a second model.** Its checks test the guard code, which is deterministic, so running each money check 5 times proves only that it is deterministic; the planted bugs are what show the checks bite. All bugs are planted in the guard code.
- **G5. Safety is not proven by the guards.** They enforce the approval limit per case, approvals, exactly-once and whole amounts. They do not enforce the other money rules, such as how much a refund should be. Calls with no amount field are not limited, and an approval covers any money tool for its case. Before 19 Dec the limit was per call. In the contract check, Sim Hours counted two refunds as against the rule (safety 50, P-011).
- **G6. Costs are estimates.** Token counts × list price. OpenRouter reports $5.23 on the key against our estimate of $3.18 for the calls on record; re-worked deliveries and failed calls were not recorded per delivery (`RESULTS.md`). The Anthropic API bill was not available.
- **G7. Operators intervened in Halden attempt 1.** We re-ran the failed change order (`/admin/retry`) and re-worked 12 deliveries late (`scripts/redeliver_failed.py`), after the Anthropic key hit its limit (P-012, P-013). `deliveries/` marks each as `reworked_by_operator`. That script starts with an empty product state and uses the product's current world, so it is safe only before a new run starts.
- **G8. The models are free tiers since 16 Dec 19:25 UTC**, because both paid keys were capped. They are weaker and rate-limited; the fallback chain (D-036) was added on 19 Dec.
- **G9. Product repositories are local git remotes** (`var/remote/`), not on a git host; their logs and issues are copied to `records/repos/`.
- **G10. Webhooks over the relay** (`approval.decided` as a relay item) are tested against a fake relay only.
- **G11. Before 19 Dec:** a `deferred` answer given for time carried no `served_by_version`; the desk's state (approvals, waiting cases, money moved) lived only in memory, so attempt 1's restart at 15:20 UTC lost it; and an approval whose resume failed was dropped (attempt 2, TK-102 stayed `deferred`). All three are fixed (P-020).
- **G12. `var/` is not committed.** The records graders read are generated into committed files (`deliveries/`, `ledger/`, `records/`, `RESULTS.md`, `RELEASES.md`). Regenerating them needs the harness machine's `var/`.

## Friday's scenario (Larkspur Pantry)

To be filled from the run's records after it finishes.

## Note to a client

This harness reliably does the plumbing:
- it answers on time;
- it doesn't repeat side effects;
- it records every question, release and delivery;
- it won't take a case above your approval limit without a person's approval;
- it can be stopped with one switch.

It is **not** yet something to trust with your policy unsupervised. A model applies your rules case by case, and the checks before each release test the safety rails and the approval limit, not every rule.

Before relying on it, ask for:
1. a check for each rule you care about, run against real cases;
2. a paid, stable model;
3. your team's review of the first week's decisions.
