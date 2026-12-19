# Design

```
Sim Hours ──(HTTPS + Standard Webhooks signature  |  or relay: we poll its inbox)──► front door (harness/frontdoor)
                                                                                     │ submit_order → back office (background)
                                                                                     │ deliver      → fleet → live version
   back office (harness/build/backoffice.py), one order:                            ▼
   discover (model) → build (code: repo, issues, commit) → gate (code: hidden checks) → release commit → deploy + switch
        │                       │                                │
   conversations/          var/remote/<product>.git          var/checks/<product>/<version>/   (outside every working copy)
```

## Front door

`harness/frontdoor/` serves the four contract tools: `describe`, `submit_order`, `order_status` and `deliver`. They are plain async functions (`service.py`) behind two transports:

- **HTTPS** (`server.py`): MCP Streamable HTTP, stateless, JSON responses (quick tunnels don't carry SSE). Every request needs a valid Standard Webhooks signature (`signing.py`, 5-minute tolerance), and a repeated `webhook-id` gets the first answer again. The secret is checked at start-up (P-018).
- **Relay** (`relay.py`): 3 waiting polls on `endpoint_inbox_next` (the limit is 4). Each item is claimed (`endpoint_inbox_ack`), handled by kind (call, health, probe, webhook), and answered (`endpoint_reply`). A re-offered `message_id` gets its first reply again.

Exactly-once lives in SQLite (WAL, `store.py`): orders are keyed by `run_id:order_id` and deliveries by `run_id:request_id`. A re-run of a scenario reuses ids under a new run, which is why the run is part of the key (P-009). Requests that arrive concurrently with the same id share one in-flight job. `deliver` answers within 50 s: slower work answers `deferred` with the version serving it, and finishes in the background.

## Discovery and the mold

`harness/discovery/discover.py`:
- The model reads `view` (brief and people) and asks people questions with `ask_person`. A budget in code allows 45 questions (the world allows 60), and a retried order counts the questions it already asked.
- Every question and answer goes to `conversations/<product>/<order>.<run>.jsonl`.
- The result is a **mold**, schema-checked (`check_mold`) and re-asked if malformed (P-013). It holds:
  - the approval limit in minor units with its source;
  - the delivery kinds;
  - the rules, each with `source` (the question that produced it), `reason`, and `default: true` where nobody said;
  - reply guidelines, escalation and open questions.
- A change order starts from the live mold and produces the next version.

Copies of each mold are in `conversations/<product>/molds/`.

## Stages and how each is routed

| Stage | Routed to | Why |
|---|---|---|
| discover | model (`HARNESS_DISCOVERY_MODEL`, with fallbacks) | Judgement over people's answers; the discovery score depends on it |
| build | code | Creating repositories, issues and commits must be repeatable and attributable |
| gate | code (no model) | A model must not grade money safety |
| release / deploy | code | Never callable by a model |
| desk (each delivery) | model (`HARNESS_DESK_MODEL`, with fallbacks) inside code guards | Reading a ticket and choosing actions needs a model; money limits do not |

The models changed twice because keys ran out, and a fallback chain was added for free-tier rate limits (RESULTS.md, "Routing changes"; D-028, D-031, D-032, D-036).

## The product: a repository, and what runs

`harness/repo/git_repo.py`:
- The first order for a product creates `var/remote/<product>.git` and a working copy under `var/workdir/`. It copies in the runtime kit (`app_kit/desk.py`, `guards.py`) and commits as `verified-delivery-harness[bot]`.
- Each version opens **one issue per new or changed mold rule** (issues are files: `issues/<n>-<slug>.md` + `issues/index.json`). It commits the mold (`Stage: build`), and after the gate commits `RELEASE.json`, which closes the issues and is tagged `v<version>` (`Stage: release`).
- Every commit carries the trailers `Refs: #n`, `Harness-Run: <run id>` and `Stage:`. The release sha goes to Sim Hours in `mark_build_complete` / `report_change_live` and to `ledger/`.

What runs is the **desk** (`app_kit/desk.py`): the model works through the client's live services with the mold as its policy, inside guards that are code (`app_kit/guards.py`):
- idempotency keys made from the call itself, never by the model;
- money above the mold's approval limit refused without a matching approved approval;
- a money tool done once per case, even when a request is re-sent.

Asking for approval makes the delivery `deferred`, and the `approval.decided` webhook resumes it.

## Where the checks live, and how builders are kept from them

`harness/examiner/examiner.py` writes the checks **by code from the mold** into `var/checks/<product>/<version>/checks.json`. That's in the harness's own state, git-ignored, outside every product working copy (`var/workdir/`) and never in a prompt. The building side cannot reach them:
- the discovery model has no file tools (only the world's tools);
- the product working copy holds only the mold and the kit.

The gate (`run_gate`):
1. runs every check against the real `app_kit/guards.py`. Money and once-per-case checks run **5 times each**.
2. plants **8 known bugs** in copies of the guards (off-by-one limit, unit mistake, rejected approval accepted, wrong subject, smaller approval, random key, key ignoring arguments, paying twice). **Each must be caught.**
3. searches the working copy and the conversation logs for the checks' **canary**, which must not appear.

Any failure stops the release. The gate record (`gate.json`: each check, each bug and what caught it, and which rules each check covers) is copied to `records/gates/`.

## Deployment, traffic and the change-over

`harness/deploy/fleet.py`: a version is a Desk object in the harness process.

- `deploy` starts the new version **beside** the old one.
- `switch` moves live traffic with one assignment. Deliveries already running finish on the old version; the next one goes to the new version. There is no gap and no drain wait.
- Approvals and pending cases live in a per-product state shared by all versions, so a case waiting for a person survives the switch.
- Every answer carries `served_by_version`, and every delivery is a line in `ledger/` and `deliveries/`.

The registry (`var/state/products.json`) restores live versions after a restart.

## How a change goes live

`submit_order(kind=change)` → discovery starting from the live mold → mold v(n+1) → issues only for changed or new rules → the full check suite again (regression) → release commit → deploy beside v(n) → switch → `report_change_live` with the release commit. Traffic is served throughout.
