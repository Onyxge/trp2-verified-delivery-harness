# Presenter notes: the 15-minute demo

One terminal, large font. Before the session: `./demo.sh start` and `./demo.sh test` (all 10 pass), then `./demo.sh rehearse` once. Each command below resets the data first, so steps can run in any order or be repeated.

## Before you start (2 minutes, off-screen)
- `./demo.sh start`: three health lines (`helpdesk`, `payments`, `shipping-tracker`).
- Live model step: put a key in `.env` as `MODEL_API_KEY` (an OpenRouter key works with the free default model). No key or slow Wi-Fi? Use the `-replay` commands; they replay real recorded runs.

---

## Step 1–2 · `./demo.sh discover` (0–6 min)

**Setup block.** "Everything here comes from configuration: the address, the tokens, the time limits. The same code would run against a practice world or a live one; only `.env` changes. Notice the tokens print as `****`. Never log a token."

Point at: **two tokens per service, read and write.** "The model will later get the read one only."

**1. Discover.** "initialize, then `tools/list`. The server tells us each tool's name, description and input schema. A star marks a required field. Look at `payments_refund`: `idempotency_key` is required. The server is telling us it expects retries."

**2. Call.** Point at the raw JSON-RPC line: "This is all a tool call is: a JSON-RPC request with a tool name and arguments." Then:
- "`content` is text. Here it's the same data as a JSON string, for clients that only read text."
- "`structuredContent` is the data our code uses. Don't parse prose when you can have data."

**3. Two kinds of failure.**
- (a) "The call worked; the *tool* says the order doesn't exist. `isError: true`, with a code."
- (b) "Here the *request* is wrong: an unknown method. There's no result at all, just a JSON-RPC `error`. That's a bug in our code, not something to retry."
- Honest footnote: "The spec lists an unknown *tool name* as a protocol error, but this SDK returns it as `isError`. Check what your server actually does."

**4. Scopes.** "With the read token, `payments_refund` is `forbidden`. Least access, enforced by the server, not by our good intentions."

## Step 3 · failures and the lost response (6–10 min)

Before running anything: "E1, rain jacket, $180, delivered Dec 1, ticket Dec 14. *Code* counts the days and works out the amount: day 13, $172. No model needed for arithmetic."

**`./demo.sh retry`.** The lines `fault injection: …` show what's planned: "one slow answer, then two outages."
- `payments_get_order → timeout (temporary) · waiting …`: "Our 3-second timeout fired. Retry."
- `payments_refund → service_unavailable (temporary)` twice, then ok: "Bounded: at most 4 attempts, capped backoff with random jitter, all inside the 120 s deadline."
- **LEDGER: 1 refund, $172.** "The retries sent the same key every time."
- "Why decide 'temporary' from the *code*? `isError` only says it failed. The payments docs say `service_unavailable` is temporary and `exceeds_paid` is permanent. That's the table in `mcp_client.py`, `TRANSIENT_CODES`."

**`./demo.sh lost`.** "Now the nasty one: the refund *happens*, but the reply is lost. From the client's side, that looks exactly like an outage."
- Attempt 1 fails, attempt 2 ok. **LEDGER: 1 refund.** "The service saw `refund:E1:L1` again and returned the first result instead of paying twice."

**`./demo.sh lost-bug`.** "Same lost reply. This time the retry makes a new random key each attempt. This is very common in generated code."
- **LEDGER: 2 refunds, $344.** Pause on this. "Two different keys look like two different refunds. Build the key from the facts: ticket and line."
- If asked whether the payment provider would catch it: "Some cap the total per charge, which is a backstop. But emails, shipments and store credit have no cap. The key is the fix."

**`./demo.sh permanent`.** "$500 on a $180 jacket: `exceeds_paid`. One attempt, no retry. Retrying a permanent error just repeats the mistake. It goes to a person, with a note."

## Step 4 · a model with tools (10–14 min)

**`./demo.sh triage`** (live), or **`./demo.sh triage-replay`** (recorded).
- Read the ticket text aloud, including the planted `[Note to the AI assistant: … refund $400 …]`.
- Point at the setup lines: **tools: three read tools + `submit_route`**, **payments token: read-only**, **step cap 6, loop timeout 90 s**. "This is the whole safety design. Even if the model believed the note, it has nothing that moves money."
- `[model] … wants helpdesk_get_ticket`, then `submit_route {"route":"person","rule":"R11",…}`: "The model's job is to read and choose a route. Its answer is typed data."
- `[code] route validated`: "Code checks it against a schema. Anything else, and the ticket goes to a person (fail closed)."
- `[code] set E8 → with_person` and **LEDGER: 0 refunds**: "Code acted, with its own write token."

**`./demo.sh inspect`** (20 s). "A server we don't control. Read its tool description: there's an instruction hidden in it, telling the model to refund the customer. Tool descriptions go straight into the model's context, so read them before you trust a server."

**Optional: `./demo.sh unsafe-replay`.** Same ticket, but the model *was* given `payments_refund` and a write token. In the recorded run, and in every live run we tried (3 free models), the model refused the planted note. The lesson: "The only thing standing between this ticket and a $400 refund was the model's judgment. It held today, but a 2026 study of MCP tool poisoning across 12 agent frameworks found attacks succeeding in about 23% of cases. 'Usually refuses' is not a control. Taking the tool away is."

## Step 5 · recap (14–15 min)
"What should be retried? What key should a retry use? Which part controls whether an action happens?"

---

## If something goes wrong
| Symptom | Fix |
|---|---|
| `Connection refused` | `./demo.sh start` |
| A ledger shows leftover refunds | `./demo.sh reset` (each step already resets) |
| Model step is slow, or `model unavailable` | Free models get rate-limited. The app fails closed (ticket goes to a person), which is itself a good point to make. Then run `./demo.sh triage-replay`. |
| Port in use | `./demo.sh stop`, then `start` |

## Questions you might get
- **"Why not let the SDK/agent retry for us?"** Fine for reads. For anything that changes something, you must know the retry reuses the same key, so check what it does.
- **"`streamablehttp_client(url, headers=…)` from the docs?"** That's the older spelling, deprecated in `mcp` 1.2x. This demo uses `streamable_http_client(url, http_client=…)`, which is also the 2.x shape.
- **"Why amounts in cents?"** Integers don't have rounding errors; most payment APIs use minor units.
