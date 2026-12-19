# Verified Delivery Harness (TRP2 Week 2 reference build)

A harness behind one MCP front door that implements Sim Hours' **Factory contract v1**:

1. It takes a client's order through `submit_order`.
2. It interviews the client's people.
3. It writes their rules into a mold.
4. It creates the product's repository and issues, checks the release with hidden checks, and deploys it.
5. It serves live traffic through `deliver`.
6. It ships change orders without stopping traffic.

How it is built: [DESIGN.md](DESIGN.md). What it can and cannot be trusted with: [CLAIMS.md](CLAIMS.md). Results: [RESULTS.md](RESULTS.md) and [RELEASES.md](RELEASES.md).

## Start it

Needs Python 3.12 and [uv](https://docs.astral.sh/uv/). Secrets are never in this repository. They live in `~/.config/trp2-harness/secrets.env` (`.env.example` lists the names):
- `SIMHOURS_WHSEC` for HTTPS, or `SIMHOURS_RELAY_KEY` for the relay;
- a model key in `SIMHOURS_MODEL_OPENAI_API_KEY` (OpenRouter) or `SIMHOURS_MODEL_ANTHROPIC_API_KEY`;
- `SIMHOURS_GIT_REMOTE` and `SIMHOURS_WORKDIR` for product repositories (default `./var/remote` and `./var/workdir`).

```bash
uv sync
uv run pytest -q                 # 33 tests: contract, relay, signing, repos, gate, fallback, guiderails, restart, switch

# Relay transport (no public address): connects out to Sim Hours
scripts/start_relay.sh

# or HTTPS transport: the front door on $PORT behind a Cloudflare quick tunnel
scripts/run_local.sh             # then: scripts/tunnel.sh, and register https://<tunnel>/mcp in Sim Hours

# After runs: regenerate every record graders read (no figure is typed by hand)
uv run python scripts/records.py

# Check a mold offline: the examiner's checks and the gate's planted bugs (no release, no model)
uv run python scripts/examine_mold.py conversations/<product>/molds/<mold>.json records/gates/<name>
```

Operator tools, local only, with `x-admin-token`:
- `POST /admin/kill/<run_id>` is the run's kill switch; a file `var/state/KILL` stops every run.
- `POST /admin/retry/<order_id>` re-runs a failed order.
- `scripts/redeliver_failed.py` re-works deliveries that failed during a model outage.

The last two were used once on 16 Dec, as disclosed in CLAIMS.md. After a restart the harness resumes interrupted orders by itself.

## Coding harnesses and models registered

| Role | Model | Where it is set |
|---|---|---|
| Discovery (interview + mold) | `z-ai/glm-5.3:free` (OpenRouter); until 16 Dec 19:25 UTC, Claude Sonnet 5.5 | `HARNESS_DISCOVERY_MODEL` |
| Desk (each delivery) | `nvidia/nemotron-3-ultra-550b-a55b:free` (OpenRouter); until 16 Dec 19:25 UTC, Claude Sonnet 5.5 | `HARNESS_DESK_MODEL` |
| Fallbacks when a model is rate-limited | Nemotron Ultra → GLM 5.3 → Gemma 4 31B (`:free`) | `HARNESS_MODEL_FALLBACKS` |
| Build, examiner, gate, deploy | none: code | `harness/repo`, `harness/examiner`, `harness/deploy` |

**No coding harness is registered as a stage.** No agent writes product code: each product is the harness-owned desk (`app_kit/`) configured by its mold. Our Week 1 routed coding harness (Pi 1.8.0 + routing plugin, [routed-harness-pi-plugin](https://github.com/Onyxge/routed-harness-pi-plugin)) would be the implement stage. It is not wired in, because both models its policy routes between are on capped keys (CLAIMS.md G2, D-038). Why the models changed, and what it did to cost and speed: RESULTS.md, "Routing changes".

## Layout

```
harness/frontdoor/   MCP front door: HTTPS server + signature check (server.py, signing.py), relay loop (relay.py),
                     order and delivery state with idempotency (service.py, store.py: SQLite WAL)
harness/world/       client for the world's MCP server (retries, sessions, JSON or SSE)
harness/discovery/   the interview (ask_person within a budget) and the mold (schema-checked)
harness/repo/        product repositories and issues, created and committed by the harness's bot identity
harness/examiner/    checks written from the mold into var/checks/, the gate, planted bugs, the leak canary
harness/build/       the back office: discover -> build -> gate -> release -> deploy, each stage in ledger/
harness/deploy/      versions side by side, the traffic switch, app webhooks
harness/models/      one model client (Anthropic Messages API format, any base URL), fallbacks, prices
harness/records/     the ledger writer
harness/guiderails/  the run's model budget and kill switch
app_kit/             the runtime every product runs on: the desk (desk.py) and its guards (guards.py)
scripts/             start scripts, records.py (generates the records), examine_mold.py, operator tools
tests/               contract tests (front door, relay), unit tests (signing, repo + gate, fallback)
ledger/ conversations/ deliveries/ records/   the records (see CLAIMS.md for what each backs)
docs/                decision-log.md, problem-log.md, milestones.md
tutorials/           Session 2 teaching material (not part of the harness)
```

## Credits and what is ours

- **Libraries used, not copied:** the official MCP Python SDK (`mcp` 2.3) for the server, `httpx`, Starlette and uvicorn, and SQLite from the Python standard library. Nothing from another project is vendored.
- **Ours:** everything under `harness/`, `app_kit/`, `scripts/` and `tests/` was written for this project. It was written with **Claude Code (Claude Opus 5.5) working under the author's direction**; each design decision and its author is in `docs/decision-log.md`, and each failure is in `docs/problem-log.md`.
- **Ideas borrowed (no code):** Standard Webhooks signing, idempotency keys (Stripe/AWS practice), blue-green switching (Fowler), hidden checks and planted bugs (mutation testing), and the research in `reports/`.
