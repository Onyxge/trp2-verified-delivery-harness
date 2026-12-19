# Pre-project requirements

Fill this in **before** we build. Tick each box when done and write the answer on the `→` line.

Never paste a secret's value in this file. Write only *where* it is stored.

**Deadlines:**

| Run | Due (UTC) |
|---|---|
| Interim (Halden Trail run) | Wed 16 Dec, 20:00 |
| Friday run, sandbox run, code repository | Sat 19 Dec, 20:00 |

The Friday scenario opens Fri 18 Dec at 06:00 UTC.

---

## A. Sim Hours access

- [x] A1. I can open Sim Hours and see **My agents → Endpoints**. (16 Dec: 0 of 3 endpoints, 100 checks per day)
- [x] A2. I can see the **Interim (Halden Trail)** assignment.
  → Does it require one transport (HTTPS or Relay)? No restriction listed (16 Dec). Scenario `halden-trail` v2.0.1, **5 attempts**, due 2026-12-16 20:00 UTC, scenario length 52 h of virtual time.
- [ ] A3. I can see the **sandbox run** assignment and its limits.
  → CPU:
  → Memory:
  → Disk:
  → Run time:
  → Budget (USD):
- [ ] A4. I know where to push the image (my registry repository in Sim Hours).
  → Registry address:
- [ ] A5. The Sim Hours host address, needed for the relay backup (`/api/mcp/relay`).
  → Host:
- [x] A6. The `factory-contract-check` scenario is visible, so we can run it after Check contract. (100 attempts, about 12 minutes per run)

## B. Model access (Week 2 uses our own keys; free tiers are enough)

- [x] B1. Which provider or providers will we use?
  → Provider(s): Anthropic API (builder) + OpenRouter (examiner, extraction). See D-013.
  → Model names for the builder:
  → Model names for the examiner (a different family from the builder is better): OpenAI Sol via OpenRouter (D-015)
- [x] B2. Keys are stored in `~/.config/trp2-harness/secrets.env`, outside the repository.
- [ ] B3. Free-tier limits (requests per minute and per day) for each model.
  → Limits:
- [ ] B4. Smoke test: one call per key works from this machine.
- [ ] B5. Spending cap for our own runs, used to set `SIMHOURS_BUDGET_USD` locally.
  → Cap in USD:

## C. Local machine (checked on 15 Dec: arm64 Mac)

| Tool | Needed for | Status |
|---|---|---|
| Python 3.12 | the harness | ✅ 3.12.16 installed |
| `uv` | dependencies and running | ✅ 0.13.10 |
| `git` | product repositories | ✅ 2.54.0 |
| `gh` | the harness repository on GitHub (Final 3) | ✅ 2.106.0 |
| Node 22 | only if we register the Claude Agent SDK or Codex | ✅ v22 |
| `cloudflared` | the quick tunnel | ✅ 2026.12.0 (installed 16 Dec) |
| Docker with buildx | the `linux/amd64` image for the sandbox | ❌ install Docker Desktop, OrbStack or Colima |

- [x] C1. `cloudflared` is installed.
- [ ] C2. A Docker runtime is installed and `docker buildx build --platform linux/amd64` works.
- [ ] C3. Tunnel smoke test: run `python3 -m http.server 8000` and `cloudflared tunnel --url http://localhost:8000`. The printed `https://….trycloudflare.com` address opens from a phone that is **not** on your Wi-Fi.

## D. Secrets and safety

- [ ] D1. The folder `~/.config/trp2-harness/` exists and is readable only by me (`chmod 700`).
- [ ] D2. I know the `whsec_…` secret is shown **only once** at registration, and I will save it straight into `secrets.env`.
- [ ] D3. Test mode only. No real customer data, and no personal credentials inside the harness or its image.
- [ ] D4. Is `Challenge-doc/` allowed in the submission repository, or should it be excluded?
  → Decision:

## E. Repositories

- [ ] E1. Where the harness repository (Final 3) will live.
  → GitHub URL:
- [ ] E2. Initialise git in this folder (`git init`). Commit only when I say so.
- [ ] E3. Product repositories on our machine: a local bare git repository under `var/remotes/` (D-007). Agreed?
  → yes / no:

## F. Things to get from the team

- [ ] F1. `ref_app_halden.py`, the reference app layer used as a yardstick only (P-004).
- [ ] F2. How Sim Hours calls the sandbox image on `$PORT`: signed with Standard Webhooks headers or unsigned?
  → Answer:
- [ ] F3. Do webhook retries keep the same `webhook-timestamp`, or get a new one?
  → Answer:
- [ ] F4. Does the sandbox's `SIMHOURS_MODEL_ANTHROPIC_BASE_URL` serve Claude models with tool use? Which authorisation header does it expect?
  → Answer:
- [ ] F5. Which MCP protocol version does the world server speak?
  → Answer:

## G. Decisions to confirm (see docs/decision-log.md)

- [ ] G1. D-004: Python 3.12 with the `mcp` SDK, JSON responses (no SSE).
- [ ] G2. D-006: `deliver` answers within about 30 s, otherwise `deferred`.
- [ ] G3. D-010: our own small builder loop as the default; the Claude Agent SDK only after a smoke test.
- [ ] G4. D-011: money checks run 3 times.
- [ ] G5. D-012: models extract fields; code decides money.

---

**When sections A–C are ticked, we can start milestone 1** (the contract checklist). Sections D–G can be finished in parallel.
