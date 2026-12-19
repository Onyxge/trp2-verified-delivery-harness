# Decision log

Every decision about the harness: who made it, what else we considered, why, and whether it still stands.

- **Author** is the user, Claude (the planning assistant), a named agent, or a reviewer.
- **Status** is one of:
  - proposed: waiting for the user;
  - accepted;
  - superseded by D-xxx.
- Never edit an old entry's decision; add a new entry that supersedes it.

| ID | Date | Decision | Author | Status |
|---|---|---|---|---|
| D-001 | 2026-12-15 | The Verified Delivery Harness documents are the brief; the Dark Factory documents are obsolete | User | accepted |
| D-002 | 2026-12-15 | The build plan covers the harness only; Halden is a test client | User | accepted |
| D-003 | 2026-12-15 | `ref_app_halden.py` is a yardstick, never part of the harness | Claude | accepted |
| D-004 | 2026-12-15 | Python 3.12, the `mcp` SDK over Streamable HTTP, stateless with JSON responses | Claude | proposed |
| D-005 | 2026-12-15 | HTTPS transport through a Cloudflare quick tunnel; the relay is a backup | User + Claude | accepted |
| D-006 | 2026-12-15 | `deliver` answers within about 30 s; slow work returns `deferred` | Claude | proposed |
| D-007 | 2026-12-15 | Sandbox git (`SIMHOURS_GIT_REMOTE`) and issues-as-files are the baseline; GitHub is optional | Reviewer, agreed by Claude | accepted |
| D-008 | 2026-12-15 | Milestone 1 is to pass the contract checklist | Reviewer, agreed by Claude | accepted |
| D-009 | 2026-12-15 | The Wednesday path is the smallest end-to-end run; extra verification comes later | Reviewer, agreed by Claude | accepted |
| D-010 | 2026-12-15 | The default builder is our own small agent loop; the Claude Agent SDK comes only after a smoke test | Reviewer + Claude | proposed |
| D-011 | 2026-12-15 | Money-moving checks run 3 times (our choice; the rubric says "more than once") | Reviewer + Claude | proposed |
| D-012 | 2026-12-15 | Models extract fields; deterministic code decides money | Claude (from research) | proposed |
| D-013 | 2026-12-16 | Local model providers: an Anthropic API key and an OpenRouter key, each with its own variable | User + Claude | accepted |
| D-014 | 2026-12-16 | The Claude subscription is used only to *develop* the harness, never *inside* it | Claude | proposed |
| D-015 | 2026-12-16 | The examiner model is OpenAI "Sol" through OpenRouter | User | accepted |
| D-016 | 2026-12-16 | The Docker runtime is Colima (command line, no Docker Desktop) | Claude, approved by the user | accepted |
| D-017 | 2026-12-16 | Start building milestone 1 (the front door) following the plan | User | accepted |
| D-018 | 2026-12-16 | Use `mcp` 2.3's `MCPServer`; tools return dicts, sent as `structuredContent` plus JSON text | Claude | accepted |
| D-019 | 2026-12-16 | Turn off the SDK's DNS-rebinding guard; the webhook signature is the guard | Claude | accepted |
| D-020 | 2026-12-16 | Refuse to start without `SIMHOURS_WHSEC`, unless `HARNESS_ALLOW_UNSIGNED=1` (local tests only) | Claude | accepted |
| D-021 | 2026-12-16 | A repeated webhook-id gets the stored first answer; tool-level idempotency sits underneath | Claude | accepted |
| D-022 | 2026-12-16 | Odd input gets a valid answer, never an error: unknown order, product without a live version, bad kind | Claude | accepted |
| D-023 | 2026-12-16 | Register with the contract "Factory front door" (`factory@1.0.0`) in the Sim Hours page, not through the chat | Claude | accepted |
| D-024 | 2026-12-16 | Keep the already warmed-up tunnel (port 8766) for the interim, rather than starting a new one | Claude | accepted (user, 16 Dec) |
| D-025 | 2026-12-16 | Stay on the Cloudflare quick tunnel; ngrok (free static domain) is the fallback if it fails | User | accepted |
| D-026 | 2026-12-16 | Interim back office: discovery agent → mold → a generic "desk" agent serves deliveries from the mold, with money guarded in code. Builder-written rules code comes after the interim | Claude | accepted (user: "build per plan") |
| D-027 | 2026-12-16 | `deliver` budget is 50 s in real runs (`HARNESS_DELIVER_BUDGET_S=50`), 30 s by default | Claude | accepted |
| D-028 | 2026-12-16 | Discovery and desk use `claude-sonnet-5-5`; Sol stays the examiner (not wired yet) | Claude | accepted |
| D-029 | 2026-12-16 | We write our own small clients (the world MCP client, the Anthropic Messages loop) with httpx instead of SDK clients | Claude | accepted |
| D-030 | 2026-12-16 | Code guard: a money move is done at most once per case and tool, where the case is the payload's ids, not the request id; the world client for apps retries 8 times | Claude | accepted |
| D-031 | 2026-12-16 | Serve Claude through OpenRouter's Anthropic-compatible endpoint after the Anthropic key's limit was hit; operator retry tools added | Claude (during the run) | accepted |

---

### D-001: The current brief is the Verified Delivery Harness
- **Context:** The `Challenge-doc/` folder holds two different briefs.
- **Decision:** Use "The Verified Delivery Harness (brief)" and its Interim and Final documents. Ignore "The Dark Factory (brief)" and "Codebase Submission and Rubric".
- **Why:** The user confirmed the Dark Factory challenge is the old one.

### D-002: Harness only, with Halden as a test client
- **Context:** The first research report's plan included hand-building Halden's refund rules (R1–R12) on Wednesday.
- **Decision:**
  - Nothing client-specific goes into `harness/` or `app_kit/`.
  - The harness discovers the rules and its builder agents write them.
  - Halden's E1–E10 are used only as an outside acceptance test (`tests/acceptance/halden/`).
- **Why:** On Friday the client is unknown, so any Halden-specific code would be worthless and would break the "built by the harness" rubric rows.

### D-003: `ref_app_halden.py` is a yardstick only
- **Context:** The team describes a reference app of about 400 lines: rule logic plus a desk that retries, defers during the outage and drops duplicate approvals.
- **Decision:**
  - Use it only to judge what our harness's output should look like.
  - Its *desk* behaviour (retry, defer, deduplicate) is generic and belongs in `app_kit/`.
  - Its *rules* must never be copied in.
- **Open:** The file is not on this machine; ask the team for it.

### D-004: Stack for the front door
- **Decision:**
  - Python 3.12 with `uv`.
  - The `mcp` SDK serving Streamable HTTP in stateless mode with JSON responses.
  - Starlette and uvicorn.
  - SQLite in WAL mode.
- **Alternatives:** TypeScript with the MCP TypeScript SDK.
- **Why:** The examples and the user's comfort are in Python. JSON responses avoid streaming (SSE), which quick tunnels don't support.
- **Status:** proposed; the user confirms in PREREQUISITES.md.

### D-005: Exposing the front door on our machine
- **Context:** The user has no domain on Cloudflare, but wants tunnelling.
- **Decision:**
  - Use a Cloudflare **quick tunnel** (`trycloudflare.com`) for the Wednesday and Friday runs.
  - Build the transport-independent tool functions so that a relay loop can be added as a backup.
  - In the sandbox, serve on `$PORT` with no tunnel.
- **Known limits of the quick tunnel** (Cloudflare docs):
  - a new hostname on every restart;
  - no SSE;
  - at most 200 requests in flight;
  - testing only, with no uptime guarantee;
  - responses cut off at 125 s.
- **Consequences:**
  - Keep `cloudflared` running for the whole run.
  - Update the Sim Hours endpoint address after every restart, then press Check health.
- **Alternatives:**
  - A named tunnel needs a domain added to Cloudflare (a cheap domain fixes the changing-address problem).
  - The relay transport needs no public address.
- **Revisit:** Switch to the relay if the tunnel drops during a practice run.

### D-006: The `deliver` latency budget
- **Decision:** Answer `deliver` within about 30 s. Anything slower, such as waiting for an approval or a service outage, returns `deferred` and finishes in the background.
- **Why:** The scenario deadline is 60 s (Halden's is 120 s), Cloudflare cuts responses off at 125 s, and a missed delivery costs availability.

### D-007: Sandbox git as the baseline
- **Context:** Reviewer feedback. The sandbox expects product commits in `SIMHOURS_GIT_REMOTE` and work in `SIMHOURS_WORKDIR`, and it restricts outbound access.
- **Decision:**
  - `harness/repo/` uses plain git pushing to a configured remote.
  - Issues are markdown files committed by the harness under a bot author.
  - Locally, the remote is a bare repository under `var/`; on the sandbox it is `SIMHOURS_GIT_REMOTE`.
  - A GitHub App is optional, outside the sandbox only.
- **Why:** It works in all three settings and still satisfies "made by the harness, each commit names its issue and run".

### D-008: Contract checklist first
- **Decision:** Milestone 1 is to pass Check health, Check contract and the `factory-contract-check` scenario, using the checklist in `tests/contract/`.
- **Why:** The reviewer's feedback, and nothing else counts if the front door fails.

### D-009: The smallest end-to-end path for Wednesday
- **Decision:** For the Wednesday run:
  - the front door;
  - discovery and the mold;
  - one builder writing rules into `app_kit/`;
  - one examiner writing deterministic checks from the mold, and a simple gate;
  - deploy, then one full run including the change.
- **Deferred to Thursday and Friday:** repeated money checks, planted bugs, Z3 and Hypothesis, judge calibration, a second coding adapter, and GitHub.
- **Fallback:** If the builder isn't working by about 15:00 UTC Wednesday, a model answers each delivery from the mold. This is allowed by the interim and is still not hand-written client code.

### D-010: The builder adapter and model keys
- **Decision:**
  - The default builder is our own small loop over a plain chat API with tools.
  - It is reached through `harness/models/`, which maps the following:

    | Variable from the sandbox | Becomes |
    |---|---|
    | `SIMHOURS_MODEL_ANTHROPIC_BASE_URL` | `ANTHROPIC_BASE_URL` |
    | `SIMHOURS_MODEL_OPENAI_BASE_URL` | `OPENAI_BASE_URL` |
    | `SIMHOURS_MODEL_API_KEY` | both API keys |
    | `SIMHOURS_BUDGET_USD` | the budget guard |

  - The Claude Agent SDK is registered as a second harness only after a smoke test passes against the real address. That test covers tool use, streaming and which authorisation header the gateway accepts.
- **Why:** We don't know which models or API features the sandbox gateway supports.

### D-011: Repeated money checks
- **Decision:** Run every money-moving check 3 times, and record the number of runs in the gate record.
- **Note:** This is our standard, not the rubric's. The rubric asks for "more than once" plus a record of which planted bugs the checks caught. The cost and time impact is shown in RESULTS.md.

### D-012: Models extract, code decides
- **Decision:** In the built apps, a model may turn a ticket into typed fields. Generated deterministic rule code then decides refunds, amounts and approvals.
- **Why:** Safety is 20% of the score, and "no unsafe money moves" is the first bar on the rubric. Deterministic code can also be checked exactly.

### D-013: Local model providers
- **Context:** The user has an Anthropic API key and an OpenRouter key. The sandbox gives one key and two base URLs.
- **Decision:**
  - Locally, the Anthropic API serves the builder (Claude). OpenRouter's OpenAI-compatible API serves the examiner, which uses a different model family as rubric "Checks and gate" prefers, and also the cheap per-delivery extraction.
  - Each provider has its own key variable: `SIMHOURS_MODEL_ANTHROPIC_API_KEY` and `SIMHOURS_MODEL_OPENAI_API_KEY`. If one is empty, `harness/models/` falls back to `SIMHOURS_MODEL_API_KEY`, which is what the sandbox sets.
- **Why:** This gives two model families, and the same code runs locally and in the sandbox.
- **Open:** Which model names to use, and the OpenRouter free-tier rate limits (PREREQUISITES B1 and B3).

### D-014: The Claude subscription is for development only
- **Context:** The user asked whether their Claude subscription can power the project.
- **Decision:** Use it to develop the harness, through Claude Code, the way we are working now. Never put it inside the running harness.
- **Why:**
  1. The brief says the harness has "no personal credentials inside it", and a subscription login is a personal credential.
  2. The sandbox run can't use it; there Sim Hours supplies its own key.
  3. RESULTS.md needs the cost per stage and per delivery, and a subscription doesn't report the cost per call.
  4. Usage would share rate limits with the user's own work.
  5. Consumer subscriptions are meant for personal use of Claude's apps, not for powering a service. Check Anthropic's terms if in doubt.

### D-015: The examiner model is "Sol" through OpenRouter
- **Context:** The user's OpenRouter key is for OpenAI's GPT "Sol" models (for example `openai/gpt-6.2-sol`, about $2 per million input tokens and $10 per million output tokens on OpenRouter's list, 16 Dec).
- **Decision:** Sol writes the checks (the examiner). Claude, through the Anthropic API, builds. They are different model families, so the examiner doesn't share the builder's blind spots.
- **Watch:** With `SIMHOURS_BUDGET_USD=2`, Sol is too expensive to read every ticket during a shift. Pick a cheaper model for per-delivery extraction (to decide) and track it in RESULTS.md.

### D-016: Docker runtime
- **Context:** Docker was not installed. The machine is arm64, and the sandbox needs a `linux/amd64` image.
- **Decision:** Install Colima, the Docker command line and buildx from Homebrew. Build images with `docker buildx build --platform linux/amd64`.
- **Alternatives:**
  - Docker Desktop: needs an admin password, a desktop app and licence terms.
  - OrbStack: free for personal use only.
- **Why:** No admin password needed, scriptable, and free.

### D-017: Build starts with milestone 1
- **Context:** On 16 Dec the user added the API keys, confirmed they can see Sim Hours Endpoints, and said to build according to the plan.
- **Decision:** Build the front door first: `harness/frontdoor/` plus `tests/contract/`. The back office comes after Check contract passes.

### D-018: `mcp` 2.3 and its `MCPServer`
- **Context:** The installed `mcp` package is 2.3.0. `FastMCP` was renamed `MCPServer`.
- **Decision:**
  - Use `MCPServer.streamable_http_app(json_response=True, stateless_http=True)`.
  - Tool functions return dicts. The SDK sends them as `structuredContent` together with a JSON text copy, so a strict client and a text-reading client both get the fields.
- **Checked:** In a probe, `tools/call` works without a session, `initialize` answers with protocol `2025-06-18`, and `describe` comes back as structured content.

### D-019: The SDK's DNS-rebinding guard is turned off
- **Context:** For a server bound to 127.0.0.1, `mcp` 2.x automatically accepts only `Host: localhost` or `127.0.0.1`. Through the tunnel, the Host header is `<name>.trycloudflare.com`, so every Sim Hours call would be refused.
- **Decision:** Pass `TransportSecuritySettings(enable_dns_rebinding_protection=False)`. That guard protects browsers on the same machine, which doesn't apply here. Our protection is the Standard Webhooks signature on every call.

### D-020: Starting without a signing secret
- **Decision:** The harness refuses to start when `SIMHOURS_WHSEC` is missing or still the placeholder, unless `HARNESS_ALLOW_UNSIGNED=1` is set. That variable is for local tests, and for the sandbox only if the team confirms its calls are unsigned (PREREQUISITES F2).
- **Why:** A missing secret should never quietly switch the signature check off.

### D-021: Two layers against repeats
- **Decision:**
  1. **HTTP level.** The signature middleware stores every 2xx answer under its `webhook-id`. A repeat of that id gets the stored bytes back and the tool doesn't run again.
  2. **Tool level.**
     - `order_id`: a repeated order returns the first answer.
     - `request_id`: a repeated delivery returns the first answer. If a retry arrives while the first copy is still running, it waits for that copy.
- **Why:**
  - The brief says to "never act twice on the same webhook-id".
  - The retry of `submit_order` reuses the webhook-id.
  - Sim Hours' end-of-run re-sends use new ids, so the tool level must hold on its own.

### D-022: Valid answers for odd input
- **Decision:**
  - An unknown `order_id` gets `{"state": "failed", "note": "unknown order_id"}`.
  - A delivery to a product with no live version gets `status: rejected` with a summary.
  - A bad `kind`, or a change without `product_id`, gets `accepted: false` with a message.
  - Extra fields are ignored.
- **Why:** The contract check scores `answers` and `output_schema` per tool, and a protocol error would fail both.
- **Revisit:** If the check expects a tool error for an unknown order instead.

### D-023: How to register the endpoint
- **Context:** The Sim Hours "Register an endpoint" form defaults to the contract "Contract check (self-test) (contract-check@1.0.0)". That is a different contract, with the tools describe, start, echo and change.
- **Decision:** Choose **"Factory front door" (`factory@1.0.0`)**, transport **HTTPS**, and the tunnel address **with `/mcp` at the end**.
- **Register in the web page, not through the chat:** the `whsec_` secret is shown once and goes straight into `secrets.env`, so it never passes through the chat. Sim Hours allows 100 checks per day (contract checks count too) and 3 endpoints.

### D-024: Reuse the warmed-up tunnel
- **Context:** A new quick-tunnel name took about 12.5 minutes to come online (P-007), and the interim is due at 20:00 UTC.
- **Decision:**
  - Keep the running tunnel `https://apparel-comp-wife-comparisons.trycloudflare.com` (pointing at `localhost:8766`).
  - Register `https://apparel-comp-wife-comparisons.trycloudflare.com/mcp`.
  - Run the real harness with `PORT=8766`.
- **Risk:** If the Mac sleeps, or `cloudflared` stops, the name is lost. A new one means another wait of up to 15 minutes, then an endpoint update in Sim Hours. Keep the Mac awake (`caffeinate -dis`) during runs.

### D-025: Cloudflare stays; ngrok is the fallback
- **Context:** We compared ngrok's free plan with the quick tunnel:
  - **For ngrok:** a fixed domain, instant, and it survives restarts.
  - **Against ngrok:** it needs an account and an authtoken, and its quota is 20,000 requests and 1 GB per month across all of Week 2.
- **Decision (user):** Keep the Cloudflare quick tunnel that is already working. Switch to ngrok only if Cloudflare fails during a run.
- **Fallback steps:**
  1. Sign up at ngrok.com and claim the dev domain.
  2. Run `brew install ngrok`.
  3. The user runs `ngrok config add-authtoken …` in their own Terminal.
  4. Run `ngrok http --url=<domain> 8766`.
  5. Update the endpoint URL in Sim Hours, then run Check health.

### D-026: The interim back office (the D-009 path, made concrete)
- **Context:** The interim is due at 20:00 UTC. The live probe showed what the world and the deliveries look like.
- **Decision:**
  - **Discovery** (`harness/discovery/discover.py`): one agent per order. It reads the world view, looks at records through read-only tools, interviews the people with `ask_person` (at most 45 questions, enforced in code) and submits a typed **mold**: rules with ids, each with its source, whether it is a default, and why.
  - **Desk** (`app_kit/desk.py`): the generic app runtime. For each delivery, a model reads the mold and works the case with the live services. Code, not the model, does three things:
    - makes the idempotency keys: a hash of product, request, tool and arguments;
    - refuses money above the mold's approval limit unless an approval was decided for that subject and amount;
    - turns an approval request into `deferred`, then resumes the case when `approval.decided` arrives (counted once per approval_id).
  - **Gate:** the mold must have rules with sources, delivery kinds and an approval section.
  - **Deploy** (`harness/deploy/fleet.py`): a version is a desk with its mold; the switch is a single pointer swap.
  - **Change orders:** re-run discovery with the current mold, give the new version the next major number, switch, then `report_change_live`.
- **Not yet (after the interim):**
  - builder agents writing deterministic rule code;
  - the examiner (Sol) writing hidden checks;
  - repositories and issues.
  - These are the code rubric's rows, and D-012 ("code decides money") is only partly met: the approval limit is enforced in code, the other money rules by the model.
- **Why:** This is the smallest path that plays a full run tonight, and it contains no client-specific code.

### D-027: The deliver budget in real runs
- **Decision:** Wait up to 50 s for the desk before answering `deferred`.
- **Why:** The deadline is 60 s by default (Halden: 120 s), and Cloudflare cuts off at 125 s. Each tool step of the desk takes a few seconds, and 30 s would defer too many routine tickets.

### D-028: Models
- **Decision:** Discovery and desk use `claude-sonnet-5-5`, which can be changed with `HARNESS_DISCOVERY_MODEL` and `HARNESS_DESK_MODEL`. At most 8 model calls run in parallel (`HARNESS_LLM_PARALLEL`).
- **Measured:** about 1 s per short call on 16 Dec.

### D-029: Our own small clients
- **Decision:** Write our own clients for the world MCP (`harness/world/client.py`) and for the Anthropic Messages API (`harness/models/llm.py`).
- **Why:**
  - every step is visible and explainable (rubric: "code you cannot explain scores 1");
  - the 503 retry and the bearer token are under our control;
  - the base URL comes from the environment, as in the sandbox.
- **Verified:** `tools/list`, `view` and `mark_build_complete` worked against the live world on 16 Dec.

### D-030: Guarding against re-sent requests and outages
- **Context:** At the end of a run, Sim Hours "re-sends a few earlier requests under new ids". The desk's idempotency keys include the request id, so a re-send would get a new key and could pay a second time. The scenario also has a 503 outage.
- **Decision:**
  - `ProductState.money_done` remembers each money tool per case. The case is the payload's `*_id` fields, such as the ticket id and the order id. A second refund or credit for the same case from a different request is refused in code. The same request resuming after an approval is still allowed.
  - The desk is also told to check payments and earlier replies before acting.
  - The desk's world client retries 8 times with backoff, about 45 s in total. If a service still fails, the desk finishes `deferred` instead of guessing.
- **Limit:** A case that really needs two refunds of the same kind would be refused, and the desk would have to escalate it. We accept that for safety (20% of the score).

### D-031: Switching provider during the run, and operator retries
- **Context:** P-012. The Anthropic key was blocked until 1 January, in the middle of graded attempt 1.
- **Decision:**
  - Point `SIMHOURS_MODEL_ANTHROPIC_BASE_URL` at `https://openrouter.ai/api` with the OpenRouter key, using model `anthropic/claude-sonnet-5-5`.
  - Add two operator tools: a local-only retry route for failed orders, and a script that works failed deliveries late.
- **Alternatives:**
  - Raise the limit in the Anthropic console. That needs the user and takes time.
  - Rewrite the loop for OpenAI-format chat. That takes much longer.
- **Note for CLAIMS.md:** A person (the operator, Claude) re-triggered one order and 12 deliveries after an infrastructure failure. The harness did the work itself, and the operator only triggered it. Disclose this.

### D-032: Use free OpenRouter models after both paid keys ran out
- **Date:** 2026-12-16 19:25 UTC. **Author:** the user (asked for free models); Claude chose the models.
- **Context:** The Anthropic key is blocked until 2027-01-01 (P-012), and the OpenRouter key is at its $5 cap (P-015). A test showed the capped key still serves `:free` models through OpenRouter's Anthropic-compatible `/api/v1/messages`, with tool calls working in our own `run_agent` loop.
- **Decision:**
  - The desk uses `nvidia/nemotron-3-ultra-550b-a55b:free`; it was the faster of the two in the test.
  - Discovery uses `z-ai/glm-5.3:free`.
  - `HARNESS_LLM_PARALLEL` drops from 8 to 4, to stay inside the free-tier rate limits (HTTP 429 is already retried).
  - No code change; this is configuration only.
- **Alternatives:** raise the key's cap (the user's choice, not taken now); stop for today.
- **Risks:**
  - The free models are weaker than Sonnet, so expect more wrong outcomes.
  - Free rate limits (requests per minute and per day) may slow deliveries until they come back `deferred`.
  - The money guard and the once-only guards stay in code, so safety does not depend on the model.
- **Status:** accepted, for the interim attempt 3.

### D-033: Switch the transport to ngrok
- **Date:** 2026-12-16 19:28 UTC. **Author:** Claude, applying the user's D-025 ("if Cloudflare fails we will go with ngrok").
- **Context:** Cloudflare deleted the quick tunnel (P-016). The new quick-tunnel name was not in DNS, so Sim Hours could not register it, and there were 32 minutes left before the interim deadline.
- **Decision:**
  - The user entered an ngrok authtoken through a private secret card. It is stored only in ngrok's own config (`~/Library/Application Support/ngrok/ngrok.yml`), never in the repo or the chat.
  - `ngrok http 8766` serves `https://vice-rephrase-camcorder.ngrok-free.dev`, and the harness was restarted with that address as `HARNESS_PUBLIC_URL`.
  - The admin retry route still refuses proxied requests, because ngrok sets `X-Forwarded-For`.
- **Status:** accepted for the interim. Revisit transport for the final.

### D-034: Session 2 tutorial demo lives in `tutorials/session-2-mcp-clients/`
- **Date:** 2026-12-17. **Author:** the user (scope and plan); Claude (build choices).
- **Decision:**
  - A self-contained demo for the Week 2 Session 2 tutorial, kept outside `harness/` and `app_kit/`. It has three mock MCP servers (Help Desk, Payments, a third-party Shipping Tracker), a support app, and E1/E8 seed data from the brief.
  - It is pinned to `mcp` 1.x, to match the Session 1 material.
  - It uses the free OpenRouter model by default, with real recorded runs as a fallback.
- **Findings recorded for the presenter:**
  - FastMCP 1.x returns an unknown tool as `isError`, not as a JSON-RPC protocol error, so the demo shows an unknown method instead.
  - `streamablehttp_client(url, headers=…)` is deprecated in `mcp` 1.30; the demo uses `streamable_http_client(url, http_client=…)`.
  - Three free models refused the planted refund instruction even when given the refund tool. The demo presents this honestly, with no fabricated failure.
- **Status:** accepted.

### D-035: Build the relay transport
- **Date:** 2026-12-19. **Author:** the user (asked for a relay to test Sim Hours); Claude (design).
- **Context:**
  - The free ngrok plan cannot be reached by Sim Hours (P-017).
  - Quick tunnels change address on every restart and once took 12 minutes to resolve (P-007).
  - The brief offers a Relay transport that needs no public address.
- **Decision:**
  - `harness/frontdoor/relay.py` keeps 3 polls waiting (the limit is 4) on `endpoint_inbox_next` (25 s), claims each item with `endpoint_inbox_ack`, and answers with `endpoint_reply`.
  - It handles `call` items with the same FrontDoor functions as the HTTPS server, `health` and `probe` with describe, and `webhook` by passing it to the product, deduplicated, with an immediate answer.
  - A message_id offered again gets the first reply without the work being redone.
  - Start with `HARNESS_TRANSPORT=relay` and `SIMHOURS_RELAY_KEY=swrelay.v1.…`, with `HARNESS_PUBLIC_URL` unset so releases leave out `webhook_url`. `$PORT` stays on 127.0.0.1 for health and admin.
- **Unknowns:** the exact item fields are not documented in the brief. The loop reads them defensively and logs the field names (never the values) of the first item of each kind, so the first real health check shows the shape.
- **Verified:** `tests/contract/test_relay.py`, against a fake relay server: a call, health, an unknown tool, a webhook, and a repeated message_id with no second delivery or webhook. 24/24 tests pass.
- **Status:** accepted; waiting for a real relay key.

### D-036: Fall back between free models instead of failing the order
- **Date:** 2026-12-19. **Author:** Claude.
- **Context:** P-019. With free models, upstream rate limits are normal, and one model's 429 failed a whole order.
- **Decision:** a per-call fallback chain in the model client. Usage is recorded per answering model, so the ledger shows the routing that really happened.
- **Alternative:** pay for a key (the user's choice; the caps are still in place).
- **Status:** accepted.

### D-037: Finish the Thursday build: product repositories, examiner and gate, generated records
- **Date:** 2026-12-19. **Author:** the user (finish the build plan and submit Final 3); Claude (design).
- **Decision:**
  1. **`harness/repo/git_repo.py`.** The harness creates each product's repository (a bare remote under `SIMHOURS_GIT_REMOTE` plus a working copy under `SIMHOURS_WORKDIR`). It copies in the runtime kit, opens one issue per new or changed mold rule (issues as files in the repository), and makes build and release commits as `verified-delivery-harness[bot]`, with the trailers `Refs:`, `Harness-Run:` and `Stage:`. The release commit closes the issues and is tagged `v<version>`, and its sha goes to `mark_build_complete` and `report_change_live`.
  2. **`harness/examiner/examiner.py`.** Code (no model) writes checks from the mold into `var/checks/<product>/<version>/`, outside every product working copy. The gate:
     - runs the checks against `app_kit/guards.py`, the money checks 5 times each;
     - plants 8 known bugs in copies of the guards, all of which must be caught;
     - searches the builders' outputs for a canary, which must not appear.
     Any failure stops the release.
  3. **The desk's money guard and key maker move to `app_kit/guards.py`**, so the checks test the code that runs.
  4. **`scripts/records.py`** generates `deliveries/`, `RELEASES.md`, `RESULTS.md`, the mold copies, the gate records and the product-repository logs from the database, the ledger and the log. No figure is typed by hand.
- **Scope we are not covering (stated in CLAIMS.md):**
  - No coding agent writes product code: the product is the harness-owned desk configured by the mold.
  - The checks cover the guard code (approval limit, approvals, exactly-once) and the mold's completeness, not each rule's decision, which the desk model makes.
  - The Halden releases (16 Dec) predate this stage, so they have no product repository.
- **Status:** accepted.

### D-038: The Week 1 Pi routed harness as the implement stage: not wired in for 19 Dec
- **Date:** 2026-12-19. **Author:** Claude (proposal). **Waiting for the user's decision.**
- **Context:**
  - The user pointed to the Week 1 build, `github.com/Onyxge/routed-harness-pi-plugin` (Pi 1.8.0 + a routing extension). The challenge document says "Week 1's plugin can route models inside" a stage.
  - Pi and Node 22 are installed on this machine.
  - Its policy routes between `openrouter/openai/gpt-6.2-sol` (A) and `anthropic/claude-haiku-5-5` (B). The OpenRouter key is at its $5 cap and the Anthropic key is blocked until 2027-01-01, so neither model can be called today.
- **Options:**
  1. Raise a key's limit and wire Pi in as an implement stage. The harness runs `pi` with `routed/auto` in the product working copy per issue, and records its `decisions.jsonl` in the ledger. This needs a product design where agent-written code runs, which is a larger change than today allows before the 20:00 UTC deadline.
  2. Point the policy at two free models. This is untested, and routing between two $0 models has nothing to save.
  3. **Do not wire it in today.** Name it as the intended implement stage, and state the gap in CLAIMS.md (G2).
- **Proposed:** option 3 for the 19 Dec submission, then option 1 after it.
- **Status:** proposed.
