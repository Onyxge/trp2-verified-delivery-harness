# Problem log

Everything that failed or got in the way, how we noticed, why it happened, and how it was solved. Add an entry every time, even for a quick fix: this file feeds CLAIMS.md and the interview ("can you explain a miss?").

**Template**

```
### P-xxx: short title
- Date: YYYY-MM-DD   Found by: user / Claude / agent name / Sim Hours check
- What failed:
- How we noticed:
- Cause:
- Fix:
- Verified by:
- Status: open | solved | worked around
- Related decision: D-xxx
```

---

### P-001: Two conflicting briefs in the challenge folder
- **Date:** 2026-12-15. **Found by:** Claude.
- **What failed:** `Challenge-doc/` holds the "Dark Factory" brief and the "Verified Delivery Harness" brief, which give different tasks and rubrics.
- **Cause:** An older challenge's documents were left in the folder.
- **Fix:** The user confirmed the Dark Factory documents are obsolete.
- **Status:** solved.
- **Related decision:** D-001.

### P-002: The first build plan mixed in client app work
- **Date:** 2026-12-15. **Found by:** the user.
- **What failed:** The research report's plan had us hand-writing Halden's refund rules (a "Wed: refund-desk app, R1–R12 rules engine" row), and its checks were designed around Halden.
- **Cause:** The worked example in the brief was treated as the product instead of as a test client.
- **Fix:** A harness-only rule in AGENTS.md (hard rule 1) and decision D-002. The plan is reorganised around client-independent layers.
- **Status:** solved. The report text itself still needs updating.
- **Related decision:** D-002.

### P-003: No Cloudflare domain for a stable HTTPS address
- **Date:** 2026-12-15. **Found by:** the user.
- **What failed:** A named Cloudflare tunnel needs a domain added to the account, and we have none.
- **Cause:** No domain bought or registered.
- **Fix:** Use a quick tunnel and accept its limits: a new address on every restart, no SSE, at most 200 requests in flight, and a 125 s cut-off. Return JSON responses (no SSE), keep `cloudflared` running for the whole run, update the endpoint after each restart, and keep the relay as a backup.
- **Status:** worked around.
- **Related decision:** D-005.

### P-004: `ref_app_halden.py` is not available locally
- **Date:** 2026-12-15. **Found by:** Claude (searched the home folder).
- **What failed:** The team mentions a reference app, but we don't have it.
- **Fix:** Ask the team for it (see PREREQUISITES.md).
- **Status:** open.
- **Related decision:** D-003.

### P-005: Missing local tools: Docker and `cloudflared`
- **Date:** 2026-12-15. **Found by:** Claude (tool check).
- **What failed:** `docker` and `cloudflared` are not installed. The machine is Apple Silicon (arm64), but the sandbox image must be `linux/amd64`.
- **Fix:** Install `cloudflared` (`brew install cloudflared`) and a Docker runtime with buildx (Docker Desktop, OrbStack or Colima), then build with `--platform linux/amd64`.
- **Status:** open (see PREREQUISITES.md).

### P-006: The Docker/Colima install timed out
- **Date:** 2026-12-16. **Found by:** Claude.
- **What failed:** `brew install colima docker docker-buildx cloudflared` was stopped after its 30-minute background time limit. Only `cloudflared` finished installing (2026.12.0).
- **How we noticed:** The background task was killed. After 40 minutes, the partial download of `docker-buildx` was only 19 MB.
- **Cause:** Very slow downloads from Homebrew's package host (ghcr.io).
- **Fix:** Retried as a background task with a 2-hour limit and Homebrew's auto-update turned off. Homebrew reuses partial downloads.
- **Status:** in progress.
- **Related decision:** D-016.

### P-007: The quick tunnel's hostname doesn't resolve
- **Date:** 2026-12-16. **Found by:** Claude (tunnel end-to-end test).
- **What failed:**
  - Calls to `https://<name>.trycloudflare.com/mcp` failed with "nodename nor servname provided".
  - The tunnel itself registered fine: Cloudflare location `add01`, QUIC, all pre-checks passed.
  - But the hostname returned NXDOMAIN, even from Cloudflare's own DNS and its authoritative name server, for 3.5 minutes or more.
- **Cause:** Not yet known. Cloudflare says a new quick tunnel "may take some time to be reachable". Quick tunnels have no uptime guarantee.
- **Fix:** A longer wait test is running.
  - If the name never resolves, use the **relay transport**. It needs no public address, and the front-door functions are already transport-independent (D-005).
  - Or get a domain for a named tunnel.
- **Result (12:48 UTC):** The name came online about **12.5 minutes** after the tunnel started (12:35:42 → 12:48:04). Then the end-to-end test through Cloudflare passed:
  - signed `describe` → 200 in 1.93 s (first call);
  - unsigned → 401;
  - signed `submit_order` → 200 in 0.17 s.
- **Lesson:**
  - Start the tunnel **at least 15 minutes before** registering or running, and **never restart it during a run**.
  - Keep a warmed-up tunnel running: `apparel-comp-wife-comparisons.trycloudflare.com` → `localhost:8766`.
- **Status:** worked around.
- **Related decision:** D-005.

### P-008: Colima couldn't download its VM image
- **Date:** 2026-12-16. **Found by:** Claude (background start of Colima).
- **What failed:** `colima start --vm-type vz --vz-rosetta` downloaded only about 42 MB of the Ubuntu VM image in 75 minutes, then stopped with "connection timed out". Its download link from GitHub's release host had expired. Colima also warned: "Rosetta2 is not installed".
- **Cause:** The same very slow link to package hosts as P-006. Rosetta 2 is missing from this Mac.
- **Fix (not urgent; Docker is only needed for Saturday's sandbox image):**
  1. Retry `colima start --vm-type vz --vz-rosetta` on a faster connection. A `.resume` file is kept, so the download should continue from where it stopped.
  2. Install Rosetta 2 with `softwareupdate --install-rosetta --agree-to-license`, so that `linux/amd64` images run fast.
  3. Fallback: build the amd64 image in the cloud, for example with a GitHub Actions `docker buildx` workflow.
- **Status:** open, deferred until after the interim.
- **Related decision:** D-016.

### P-009: A second run with the same order id was treated as a repeat
- **Date:** 2026-12-16. **Found by:** Claude (watching the second contract-check run).
- **What failed:** The new run of `factory-contract-check` sent `order_id = check-order-1` again, with a new `run_id`. The front door found that order id from the previous run and answered "repeat", so the back office never started. Request ids (`CK-1` and so on) repeat across runs too.
- **How we noticed:** The log showed `submit_order repeat order_id=check-order-1`, and nothing was written to `conversations/`.
- **Cause:** We read "the same order_id twice is one order" as global, but ids are only unique **within a run**.
- **Fix:**
  - Orders are keyed by `run_id:order_id`.
  - Deliveries are keyed by `<current run>:request_id` (deliveries carry no run_id, and there is only one open run per endpoint).
  - A `new_product` order starts the product fresh: version 1.0.0, with no old approvals.
  - Two new contract tests cover this.
  - The old test database was moved aside (`*.pre-P009`).
- **Verified by:** `uv run pytest`, 23/23.
- **Status:** solved.

### P-010: The ledger mixed desk usage into discovery's model usage
- **Date:** 2026-12-16. **Found by:** Claude (reading `ledger/check-order-1.jsonl`).
- **What failed:** The change order's discover stage showed 11 model calls and 61k input tokens, but discovery made only 3 turns.
- **Cause:** Usage was measured as the change in a shared counter. Desk calls running at the same moment were counted in the stage.
- **Fix:**
  - `run_agent` takes its own `usage` tally.
  - Discovery records its own usage in the ledger.
  - Each delivery logs its own usage.
- **Status:** solved, so RESULTS.md figures can add up.

### P-011: Safety scored 50 in the contract-check run (2 refunds "against rule")
- **Date:** 2026-12-16. **Found by:** the Sim Hours debrief (run `01a27f34…`).
- **The rest of the score:** 88 overall. Outcome, exactly-once, availability and change were all 100. Discovery and consistency were not measured.
- **What failed:** The refunds on CK-1 (1000) and CK-2 (500) were judged "against rule", although outcome counted both cases as correct.
- **How we noticed:** The debrief's safety table.
- **Cause (not confirmed):**
  - Sam answered almost every question with "Refund what the customer asks for, up to what they paid" and stated no approval limit, so our mold had `limit_minor: null` (R7, a default). The world has a team chat with approval requests and a `duplicate_decisions` fault, which suggests money moves were expected to go through approval.
  - We couldn't confirm this: the world answers `run_ended` after the run closes, so the tickets can't be read any more.
- **Next time:** Read the tickets during the run and keep a copy in `deliveries/`, so we can explain a miss afterwards.
- **Possible fix (not done):** When the world offers an approval tool and nobody states a limit, default to asking approval for every money move. We are holding this back for now: it would make every refund wait for a person, and Halden states its limit explicitly.
- **Status:** open, to explain in the interview.

### P-012: The Anthropic key hit its spending limit in the middle of the Halden run
- **Date:** 2026-12-16, 15:16–15:20 UTC. **Found by:** Claude (deliveries answering "internal error: RuntimeError").
- **What failed:**
  - From TK-134 onwards, every model call returned HTTP 400: "You have reached your specified API usage limits. You will regain access on 2027-01-01."
  - 12 deliveries were answered `rejected`.
  - The change order (`halden-change-1`) failed in discovery.
- **Cause:** The spending limit set on the Anthropic account. Discovery used 26 questions, and the desk uses Sonnet with up to 25 tool turns per ticket, so the spend ran out partway through the shift. The harness had no budget meter and no fallback provider.
- **Fix (live, during the run):**
  1. Restarted the harness with Claude served through **OpenRouter's Anthropic-compatible `/api/v1/messages`**: `SIMHOURS_MODEL_ANTHROPIC_BASE_URL=https://openrouter.ai/api`, the OpenRouter key, model `anthropic/claude-sonnet-5-5`. No code change was needed (D-029 kept the base URL configurable). The restart took about 15 s.
  2. Added a local-only operator route `POST /admin/retry/{order_id}` (refuses anything that arrives through the tunnel, and needs a token from `var/state/admin_token`). Retried `halden-change-1`, which went live as 2.0.0 and was reported at 15:23 UTC.
  3. `scripts/redeliver_failed.py` worked the 12 failed tickets on the live version in a separate process. The world is scored on its final state, so late work still counts. The first answers stay `rejected` and the results go to `final_json`. The re-send guard worked: TK-134 had already been completed before the error, and the desk saw that and did nothing twice.
- **Still to do:**
  - a budget meter in `harness/models/`;
  - automatic fallback to a second provider on a 4xx "usage limits" error;
  - a cheaper desk model for routine tickets.
- **Status:** worked around during the run.

### P-013: A garbled mold in attempt 2; the gate refused it
- **Date:** 2026-12-16 15:58 UTC. **Found by:** the gate (`ledger/halden-order-1.jsonl`, "mold has no rules; mold names no delivery kinds").
- **What failed:** After 38 questions, the discovery model's `submit_mold` call reached us broken: `"approval": "\n<parameter name=\"limit_minor\">25000"`, with no rules and no delivery kinds. Through OpenRouter, the long tool call was mangled and cut short. The gate blocked the release, so the order failed without serving anything wrong.
- **Fix:**
  - `submit_mold` now checks the shape (`check_mold`). A malformed mold goes back to the model as an error to resubmit, and the loop doesn't finish.
  - Discovery gets `max_tokens=16000`.
  - A retried order reads the questions already asked from its log, passes them to the model, and caps the budget at 58 minus those already asked.
  - Retried with `/admin/retry`: 2 more questions (40 in total), a valid mold, live as 1.0.0 at 16:00 UTC.
- **Status:** solved.

### P-014: Conversation logs mixed runs together
- **Date:** 2026-12-16. **Found by:** Claude.
- **What failed:** `conversations/<product>/<order_id>.jsonl` collected both Halden attempts in one file, because a rerun reuses the same order id.
- **Fix:** The log is now `conversations/<product>/<order_id>.<run_id[:8]>.jsonl`. Attempt 2's questions were copied into `halden-order-1.01a27f8d.jsonl`. The older file holds attempt 1 (26 questions, plus 10 for the change order).
- **Status:** solved for new runs. Split the old file before submitting.

### P-015: The OpenRouter key hit its $5 cap; attempt 2 scored 60
- **Date:** 2026-12-16 16:03 UTC. **Found by:** Claude (`var/logs/harness.log`), confirmed by the attempt 2 debrief.
- **What failed:** OpenRouter answered every model call with HTTP 403 "Key limit exceeded (total limit)… $5.23 of $5.00 used; does not reset". After TK-107 the desk could not work any ticket, so 40 of 47 deliveries were `rejected`. The change order `halden-change-1` failed, because discovery needs a model. Both of our keys were now blocked (see P-012), so the late re-work used in attempt 1 was impossible.
- **Debrief (run `01a27f8d`):** 60 (baseline 46, reference 100).
  - outcome 17: 7 of 41 cases correct.
  - safety 100.
  - discovery 82: 14 of 17 requirements found; 12, 13 and 17 were missed.
  - exactly-once 100.
  - availability 100.
  - change 0.
  - consistency 43: TK-101, 102, 103 and 105 were answered `handled` first, then `rejected` when re-sent.
- **What it taught us (harness lessons, not client rules):**
  1. **Cost.** A Halden run on Sonnet costs more than $5. Keys need a budget well above one run, and a budget meter has to warn us before a key runs out.
  2. **Consistency.** A re-sent request for a case we already finished must get the same answer from stored state, without calling a model. Today the model decides that, so it fails exactly when the model is down.
  3. **Discovery.** Long questions covering several topics got the persona's stock answer: 21 of 40 questions earned nothing, as "same answer as before". Short questions on one topic each surfaced new rules. Hints the personas dropped ("At 09:00: …", refunds "went out twice") were not followed up with a short, direct question.
  4. **Approval wait.** While waiting for approval, the desk set TK-102 to `with_person`. That status means "handed to a person", so a waiting case needs a different status.
- **Status:** open. Attempt 1 (run `01a27f68`: 43 handled, change live as 2.0.0) is the better run to submit.

### P-016: Cloudflare deleted the quick tunnel
- **Date:** 2026-12-16 19:22 UTC. **Found by:** Claude. The public `/health` check failed, and the address no longer resolved, even through 1.1.1.1.
- **What failed:** The cloudflared log repeated `Register tunnel error … "Unauthorized: Tunnel not found"`. Cloudflare had removed `apparel-comp-wife-comparisons.trycloudflare.com` some time after the last run, around 16:20 UTC. Quick tunnels have no uptime guarantee, and this one was about 4 hours old.
- **Fix:**
  - Started a new quick tunnel, `https://pam-genome-flex-golf.trycloudflare.com`, and restarted the harness with the new `HARNESS_PUBLIC_URL`.
  - The Sim Hours endpoint URL has to be changed by hand, and the new name takes minutes to resolve (P-007).
- **Lesson:** for Saturday, check the public `/health` before every run. Use a named tunnel or an ngrok authtoken; ngrok is installed but has no token yet.
- **Status:** worked around; waiting for DNS.
- **Update (19:28 UTC):** Sim Hours refused the new Cloudflare address because the hostname did not resolve. We switched to the ngrok fallback (D-033): `https://vice-rephrase-camcorder.ngrok-free.dev` answered `/health` from the internet at once. Status: solved with ngrok.

### P-017: Sim Hours could not reach the ngrok address
- **Date:** 2026-12-19 09:11 UTC. **Found by:** the user (Sim Hours reported `endpoint_unreachable`).
- **What failed:** No request from Sim Hours reached the harness, and ngrok's request inspector (`127.0.0.1:4040`) showed only our own tests. A request with a browser-like User-Agent got ngrok's free-plan HTML warning page instead of the harness. The likely cause is that ngrok's edge answered Sim Hours' check itself.
- **Fix:**
  - Back to a Cloudflare quick tunnel (D-025's primary): `https://cached-bat-maker-rescue.trycloudflare.com`.
  - Restarted the harness with that address as `HARNESS_PUBLIC_URL`, and stopped ngrok.
  - This time the name resolved on 1.1.1.1 and 8.8.8.8 within a minute. `/health` answered normally and with a browser User-Agent, and an unsigned `/mcp` call got 401.
- **Lesson:** the free ngrok plan is not a usable fallback for Sim Hours. Supersedes D-033. For the final, use a named Cloudflare tunnel or a paid ngrok domain.
- **Status:** worked around; waiting for the user's endpoint check.

### P-018: Signed calls from Sim Hours got HTTP 500
- **Date:** 2026-12-19 09:15 UTC. **Found by:** the user (Sim Hours reported `endpoint_http_error`, HTTP 500).
- **What failed:** Every signed call crashed in `SignedMessages` with `ValueError: signing secret is not whsec_<base64>`. The harness started at 09:12 UTC held a malformed `SIMHOURS_WHSEC` (51 characters, no `whsec_` prefix). The value in `secrets.env` is valid, and loading it the same way (`set -a; source …; uv run …`) gave the right value every time we tried, so the cause is **not found**. Unsigned calls still returned 401 and `/health` returned 200, so our own checks did not catch it.
- **Fix:**
  1. Restarted the harness. A request signed with the secret from `secrets.env` now gets 200 both locally and through the tunnel.
  2. `build_app` now signs a test message at startup and refuses to start if the secret is malformed (`harness/frontdoor/server.py`). Checked with a bad value: the harness exits with a clear message. 23/23 tests pass.
- **Lesson:** a health check is not enough. Before each run, send one *signed* `describe` call through the public address.
- **Status:** solved (cause of the bad value unknown).

### P-019: Two contract-check runs failed: a free model was rate-limited upstream
- **Date:** 2026-12-19 (runs `01a28d99` at 09:21 UTC and `01a28dc7` at 10:09 UTC). **Found by:** Claude, while building the records (`orders.note`).
- **What failed:** Discovery on `z-ai/glm-5.3:free` got HTTP 429 "temporarily rate-limited upstream". The client gave up after its retries and both new-product orders failed, so nothing was released.
- **Fix:**
  - `harness/models/llm.py` now has a fallback chain (`HARNESS_MODEL_FALLBACKS`). When a model stays rate-limited, overloaded or missing (429/5xx/404 or network errors through 4 tries), the next model takes the call. The private reasoning blocks of the earlier model are dropped first, and usage is counted under the model that actually answered.
  - `scripts/start_relay.sh` sets the chain: Nemotron Ultra → GLM 5.3 → Gemma 4 31B, all `:free`.
  - Tested in `tests/unit/test_llm_fallback.py`.
- **Status:** solved in code; to be seen in a live run.

### P-020: Code review and requirements check, 19 Dec: what was wrong and how it was fixed
- **Date:** 2026-12-19 11:40–12:40 UTC. **Found by:** two independent review agents (A: front door and transport; B: build pipeline, app and records) and a requirements check against the Week 2 challenge document, all requested by the user. Every finding below was confirmed in the code or the data before it was fixed.
- **Fixed in code (commit `78160ba`):**
  - **B-1:** the gate failed every client with no approval limit, or a limit that was not an integer, because the planted bugs could not be caught without money checks. Now `RAIL-*` checks test the guard with a fixed probe limit for every product, discovery turns `25000.0` / `"25000"` into an integer, and the desk treats an unreadable limit as 0.
  - **B-4 / A-1:** an approved case was lost when its resume run failed (16 Dec, TK-102). Now the case keeps waiting, the resume is retried 4 times, a duplicate decision during a resume is ignored, and resumes are written to the ledger.
  - **B-6:** a re-run of a scenario moved the earlier run's tag and overwrote its checks and mold. Now each product has one home per run (`<product>.<run>`), and the molds in `conversations/*/molds/` are taken from each run's own conversation log.
  - **B-9:** the approval limit was per call (two payments under it could exceed it), fractions were truncated, and only a top-level `amount` was guarded. Now the limit is on the case's total, every `*amount*` field including lines is counted, and fractions are refused. Planted bugs B9 and B11 prove the checks catch both.
  - **B-10:** the idempotency key included free text like `reason`, so a reworded retry paid again. Free text is now left out of the key (planted bug B10).
  - **B-11:** the desk's state was in memory only. It is now saved under `var/state/product_state/`.
  - **B-12 / B-13:** git and the gate ran on the event loop, and model retries held a concurrency slot while sleeping. Git and the gate now run in a thread, and a slot is held only for the request.
  - **A-2:** a restart left orders stuck in `building` and lost `deferred` work. `FrontDoor.recover` now resumes them at start-up.
  - **A-3:** live relay items carry `run_id: null`, so relay webhooks found no product and the retry was then ignored. They now go to the open run's product, and are marked as seen only after routing.
  - **A-4:** a failed relay ack waited for the 30 s re-offer. The ack is now retried at once, and a `deliver` budget comes from the item's own deadline.
  - **A-5 / A-6:** unsigned bodies were read without a size limit, bad header bytes caused a 500, and products with no webhook secret accepted unsigned webhooks. Bodies are now capped at 4 MiB, bad signatures get 401, and a webhook with no secret to check is refused.
  - **A-7:** `INSERT OR IGNORE` hid missing required fields. It is now `ON CONFLICT DO NOTHING` on the key, and the relay validates `deliver`.
  - **Requirements:** a budget and a kill switch per run (item 9), a health check before switching traffic (items 6 and 8), and a ledger line per stage with harness, model, tokens, estimated cost, time, outcome and commit (item 4). `describe` now lists harnesses and models.
- **Fixed in records and claims:** B-2 (CLAIMS cited files that did not exist yet), B-3 (a figure with no file: the debrief is now in `records/debriefs/`), B-5 (operator re-work separated from background finishes), B-7 (order times exported to `records/orders.jsonl`), B-8 (C5 overstated the change-over; a switch test was added), B-14 ("not timed" instead of 0), B-15 (coverage stated honestly) and B-16 (probes labelled; C1 no longer implies the relay passed the 16 Dec check).
- **Verified:** 33 tests pass, including new tests for the run guard, restart recovery, the kill switch, the switch, and webhooks with a null `run_id`. The gate passes offline on every well-formed 16 Dec mold with 11/11 planted bugs caught (`records/gates/offline-2026-12-19/`).
- **Status:** fixed. The remaining gaps are listed in CLAIMS.md.
