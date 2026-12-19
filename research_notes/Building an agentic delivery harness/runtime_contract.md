# Runtime engineering for the delivery harness: MCP front door, signed calls, idempotency, blue-green, prompt-injection defense

Research date: 2026-12-15. Labels used below: **[opened]** means the page was fetched and read. **[not opened]** means the claim comes from search snippets or prior knowledge and needs checking before you rely on it.

---

## Q1. MCP spec (latest), Streamable HTTP, sessions/stateless, tools, SDKs (server and client)

### Takeaway
The current MCP revision is **2026-07-28**, ratified July 28, 2026. It made the protocol **stateless**: there is no `initialize` handshake, no `Mcp-Session-Id`, and no GET stream. Every tool call is one self-describing POST, so any replica can answer it. That fits blue-green switching well. Two things still matter for a harness that also *calls* the "world" server: older servers (2025-11-25) still use sessions, and the new revision requires the mirrored `Mcp-Method`/`Mcp-Name` headers.

### Cited Findings
- **Versions and dates.** 2026-07-28 is final and was released July 28, 2026. The release candidate came out May 21, 2026. — [MCP blog: The 2026-07-28 Specification](https://blog.modelcontextprotocol.io/posts/2026-07-28/) [opened]; [Claude blog](https://claude.com/blog/bringing-mcp-2026-07-28-to-claude) [not opened]
- **Main changes in 2026-07-28** [opened, blog]:
  - The `initialize`/`initialized` handshake and the `Mcp-Session-Id` header are retired (SEP-2575, SEP-2567). Each request carries its protocol version, client identity and capabilities in `_meta`.
  - There is a new optional `server/discover` RPC.
  - "Any request can reach any server instance behind a round-robin balancer without shared storage."
  - Servers that need state "mint a handle from a tool and have the model pass it back as an argument."
  - Multi Round-Trip Requests (MRTR, SEP-2322) replace server-initiated elicitation, sampling and roots requests. The server returns `resultType: "input_required"`, and the client retries with `inputResponses`.
  - Tasks moved out of the core protocol into the `io.modelcontextprotocol/tasks` extension (SEP-2663), which is poll-based (`tasks/get`, `tasks/update`).
  - Change notifications use a single `subscriptions/listen` stream.
  - Roots, Sampling and Logging are deprecated. The old HTTP+SSE transport is deprecated.
  - List responses carry `ttlMs`/`cacheScope` hints and come back in a deterministic order (SEP-2549).
  - Auth: RFC 9207 `iss` validation, and Client ID Metadata Documents (CIMD) are preferred over Dynamic Client Registration, which is deprecated. — [MCP blog](https://blog.modelcontextprotocol.io/posts/2026-07-28/) [opened]
- **Streamable HTTP binding rules (2026-07-28)** [opened]:
  - The endpoint is a single path that accepts POST, e.g. `/mcp`.
  - Every JSON-RPC message is its own POST. The client **MUST** send `Accept: application/json, text/event-stream`.
  - A request gets back either `application/json` or a `text/event-stream` scoped to that request. Clients MUST support both.
  - A notification gets back `202 Accepted` with no body.
  - The server **MUST NOT** send independent JSON-RPC requests on the stream.
  - `Last-Event-ID` resumability is **not supported**.
  - — [Streamable HTTP, 2026-07-28](https://modelcontextprotocol.io/specification/2026-07-28/basic/transports/streamable-http.md)
- **Required headers** [opened]:
  - `MCP-Protocol-Version: 2026-07-28` is required and MUST match `_meta["io.modelcontextprotocol/protocolVersion"]`.
  - `Mcp-Method` is required on all requests.
  - `Mcp-Name` is required for `tools/call`, `resources/read` and `prompts/get`.
  - Values that are not header-safe are encoded as `=?base64?…?=`.
  - If a header does not match the body, the server returns **400 with JSON-RPC error -32020 `HeaderMismatch`**.
  - An unsupported version gets **400 `UnsupportedProtocolVersionError`**, which lists the versions the server supports.
  - An unknown method gets **404 with -32601**.
  - Tools can mark a parameter with `x-mcp-header` so it is mirrored as `Mcp-Param-{Name}`. Clients MUST support this.
  - — [same page](https://modelcontextprotocol.io/specification/2026-07-28/basic/transports/streamable-http.md)
- **Cancellation** [opened]: "Closing the SSE response stream **MUST** be treated by the server as cancellation of that request … The server SHOULD stop work on the cancelled request as soon as practical and MUST NOT send any further messages for it." — [same page](https://modelcontextprotocol.io/specification/2026-07-28/basic/transports/streamable-http.md)
- **Keep-alives and proxies** [opened]: Servers SHOULD send `X-Accel-Buffering: no` on SSE responses. They are encouraged to emit `:` comment lines periodically as keep-alives on long-lived streams. — [same page](https://modelcontextprotocol.io/specification/2026-07-28/basic/transports/streamable-http.md)
- **Security** [opened]:
  - Servers **MUST** validate `Origin`. An invalid `Origin` gets 403.
  - Servers SHOULD bind to 127.0.0.1 when running locally.
  - Servers SHOULD authenticate all connections.
  - — [same page](https://modelcontextprotocol.io/specification/2026-07-28/basic/transports/streamable-http.md)
- **Talking to older counterparts** [opened]:
  - A server that only speaks 2026-07-28 SHOULD answer GET or DELETE with 405 and ignore `Mcp-Session-Id` and `Last-Event-ID`.
  - A client detects an older server by trying a modern request first. If it gets a 400 whose body is not a recognized modern JSON-RPC error, it falls back to `initialize`, which is the 2025-era session flow.
  - In 2025-03-26 through 2025-11-25, servers could assign `Mcp-Session-Id` (ended with DELETE), offer a GET SSE stream, and resume streams with `Last-Event-ID`.
  - — [same page](https://modelcontextprotocol.io/specification/2026-07-28/basic/transports/streamable-http.md); [transports overview](https://modelcontextprotocol.io/specification/latest/basic/transports)
- **Python SDK (`mcp` on PyPI)**:
  - v2 is stable. `pip install mcp` installs 2.x.
  - v2.0.0 "supports the 2026-07-28 revision … and serves every earlier revision from the same server."
  - The current release is v2.1.1 on PyPI, or v2.2.0 per a GitHub listing. These disagree; pin a version after checking.
  - — [python-sdk releases](https://github.com/modelcontextprotocol/python-sdk/releases) [search snippet]; [PyPI mcp 2.1.1](https://pypi.org/project/mcp/2.1.1/) [not opened]
- **Python SDK v2 API changes** [opened]:
  - `FastMCP` was **renamed `MCPServer`**, and the module moved to `mcp.server.mcpserver`. The old import path is removed.
  - Use `from mcp.server import MCPServer; mcp = MCPServer("Demo")`. The decorators `@mcp.tool()`, `@mcp.resource()` and `@mcp.prompt()` are unchanged, and input schemas still come from type hints.
  - `host`, `port`, `stateless_http` and `json_response` moved out of the constructor into `run()` and the app builders. `MCPServer("x", port=9000)` raises a `TypeError`.
  - `stateless_http` only affects 2025-era clients.
  - The supported way to serve under a prefix is to mount the ASGI app from `streamable_http_app()`.
  - The experimental Tasks API was removed. The SDK does not implement the tasks extension yet.
  - Client: `async with Client("http://localhost:8000/mcp") as client: ...`
  - — [What's new in v2](https://py.sdk.modelcontextprotocol.io/v2/whats-new/)
- **Default host** [search snippet]: The v2 app factories take no port, and the **host defaults to 127.0.0.1**. — [python-sdk releases / migration](https://py.sdk.modelcontextprotocol.io/migration/) [not opened]
- **FastMCP (standalone, jlowin/PrefectHQ)** [opened, blog quote]: Jeremiah Lowin says FastMCP 4.0 will ship first-class support for the new features. — [MCP blog](https://blog.modelcontextprotocol.io/posts/2026-07-28/)
- **TypeScript SDK v2** [search snippets, not opened]:
  - The packages are split into `@modelcontextprotocol/server` and `@modelcontextprotocol/client`.
  - HTTP serving uses `createMcpHandler(factory)`, which builds a fresh server for each request.
  - The 2026-07-28 revision is **opt-in**. A hand-built Client or Server keeps speaking the 2025 protocol unless you configure version negotiation.
  - The client's `StreamableHTTPClientTransportOptions` has `requestInit` (a `RequestInit` whose `headers` can carry a static bearer token), `authProvider` (OAuth), and a custom `fetch`.
  - — [TS SDK v2 migration: supporting 2026-07-28](https://ts.sdk.modelcontextprotocol.io/v2/migration/support-2026-07-28.md); [StreamableHTTPClientTransportOptions](https://ts.sdk.modelcontextprotocol.io/v2/types/_modelcontextprotocol_client.client_streamableHttp.StreamableHTTPClientTransportOptions.html)

### Inferences
- **No session pinning is needed.** Because the 2026-07-28 core is stateless, the blue-green router can send each request to whichever instance is "live". Older 2025 clients are the exception: they get `Mcp-Session-Id` unless you set `stateless_http=True` (Python) for them.
- **`order_id` is the state handle.** It is exactly what the spec suggests ("mint a handle from a tool, pass it back"). `order_status(order_id)` needs no session.
- **Long `deliver` calls (60–300 s).** Answer with an SSE stream, send `notifications/progress` or `:` keep-alives every ~15 s so proxies and tunnels don't drop the idle connection, and set `X-Accel-Buffering: no`.
- **Cancellation versus at-most-once delivery.** A closed stream means "cancel", and the spec says SHOULD stop. Our contract instead requires that a retry with the same `request_id` returns the first result. So run the money-moving work as a durable job keyed by `request_id`, not inside the HTTP handler. On cancel, stop *streaming*, and let the job either finish or stop at a safe checkpoint. The SHOULD leaves room for this.
- **Bearer token from Python (verify).** Pass an `httpx` client or headers with `Authorization: Bearer …`. In v1 the call was `streamablehttp_client(url, headers={...})`. I did not confirm the exact v2 keyword, so check the v2 client docs.
- **The world server's version is unknown.** The harness's client must handle both eras. The SDK `Client` should negotiate; if you hand-roll the client, use the fallback rule above.
- **Signatures and the SDK.** The MCP SDK parses the JSON body itself. Standard Webhooks verification must therefore happen **before** the SDK sees the request, in ASGI middleware that buffers the raw bytes and replays them (see Q2).

### Gaps
- I did not open the Python SDK v2 pages on "Add to an existing app", the HTTP client, or auth. The exact v2 client-header API and any `allowed_hosts`/DNS-rebinding settings, which may reject non-localhost `Host` headers in a container or tunnel, are **unverified**. In v1 these were `TransportSecuritySettings`.
- I did not open the FastMCP 3.x/4.x docs, so its current version and stateless flags are unverified.
- I found no SDK version numbers for TypeScript.
- The tasks extension is not in the Python SDK, so long work needs our own job store.

---

## Q2. Standard Webhooks: exact signing/verification, libraries, tolerance, constant-time compare, raw body

### Takeaway
The signature is HMAC-SHA256 over `"{webhook-id}.{webhook-timestamp}.{raw body}"`. The key is the base64-decoded secret after removing the `whsec_` prefix. The header is `v1,<base64sig>` and may hold several space-separated signatures. The reference Python library uses a **5-minute** tolerance and compares with `hmac.compare_digest`. Always verify the **exact raw bytes**; never re-serialized JSON.

### Cited Findings
- **Headers** [opened]:
  - `webhook-id` is unique per message and stays the same across retries.
  - `webhook-timestamp` is integer Unix seconds.
  - `webhook-signature` holds one or more signatures, separated by spaces.
  - — [Standard Webhooks spec](https://github.com/standard-webhooks/standard-webhooks/blob/main/spec/standard-webhooks.md)
- **What is signed** [opened]:
  - v1 (symmetric) signs `msg_id.timestamp.payload` with HMAC-SHA256.
  - v2a (asymmetric) uses ed25519 over `endpoint_id.msg_id.timestamp.payload`.
  - v1a is deprecated.
  - Secrets are 24–64 random bytes, base64 encoded, with the prefix `whsec_`.
  - Several signatures allow key rotation: "consumers can try to verify each signature until one matches."
  - — [spec](https://github.com/standard-webhooks/standard-webhooks/blob/main/spec/standard-webhooks.md)
- **Verification rules** [opened]:
  - Use a constant-time comparison.
  - Reject timestamps outside "some allowable tolerance". The spec does not name a value.
  - Use `webhook-id` as an idempotency key. The spec's example keeps IDs in Redis for 5 minutes.
  - "The payload sent is the same as the payload signed." Parsing and re-serializing JSON breaks verification.
  - — [spec](https://github.com/standard-webhooks/standard-webhooks/blob/main/spec/standard-webhooks.md)
- **Payload and operations** [opened]:
  - The payload is `{type, timestamp, data}`, where `type` is dot-delimited (e.g. `approval.decided`). Keep payloads under ~20 KB.
  - Senders retry with exponential backoff and jitter, e.g. 5s, 5m, 30m, 2h, …, up to ~75 h.
  - Any 2xx counts as success. 3xx counts as failure. 410 disables the endpoint. 429/502/504 cause throttling.
  - Recommended sender timeout is 15–30 s.
  - — [spec](https://github.com/standard-webhooks/standard-webhooks/blob/main/spec/standard-webhooks.md)
- **Reference Python implementation** [opened]:
  - `webhook_tolerance = timedelta(minutes=5)`. Errors are "Message timestamp too old" and "too new". The check covers both directions.
  - The secret is set up as `if whsecret.startswith("whsec_"): strip` and then `base64.b64decode(whsecret + "==")`.
  - The signed content is `f"{msg_id}.{timestamp}.".encode() + payload_bytes`.
  - Signatures are split with `msg_signature.split(" ")`.
  - The comparison is `hmac.compare_digest(expected_sig, versioned_sig.encode())`.
  - Header names are lowercased, so lookup is case-insensitive. There is no `svix-` fallback.
  - — [webhooks.py](https://github.com/standard-webhooks/standard-webhooks/blob/main/libraries/python/standardwebhooks/webhooks.py)
- **Packages** [search snippets]:
  - `standardwebhooks` is on PyPI and npm. Usage: `Webhook(secret).verify(payload, headers)`, which raises `WebhookVerificationError`.
  - A Zapier doc shows the TS form `import { Webhook, WebhookVerificationError } from "standardwebhooks"`, returns 400 on failure, and passes the raw body string.
  - Reported versions differ (1.1.0 versus 1.3.0).
  - Svix's own library also exports `WebhookVerificationError`, so watch the import source.
  - — [PyPI standardwebhooks](https://pypi.org/project/standardwebhooks/) [not opened]; [Zapier verify docs](https://docs.zapier.com/white-label/connection-webhooks/verify-signatures.md) [not opened]

**Minimal verifier, if you want no dependency.** It mirrors the reference implementation:
```python
import base64, hmac, hashlib, time
def verify(secret: str, headers: dict, body: bytes, tol=300) -> None:
    h = {k.lower(): v for k, v in headers.items()}
    mid, ts, sigs = h["webhook-id"], h["webhook-timestamp"], h["webhook-signature"]
    if abs(time.time() - int(ts)) > tol: raise ValueError("timestamp out of tolerance")
    key = base64.b64decode(secret.removeprefix("whsec_"))
    expected = base64.b64encode(hmac.new(key, f"{mid}.{ts}.".encode() + body, hashlib.sha256).digest())
    for s in sigs.split(" "):
        ver, _, sig = s.partition(",")
        if ver == "v1" and hmac.compare_digest(sig.encode(), expected): return
    raise ValueError("no matching signature")
```
**ASGI raw-body middleware pattern.** Verify, deduplicate on `webhook-id`, then replay the body to the MCP app:
```python
async def app(scope, receive, send):
    if scope["type"] != "http": return await inner(scope, receive, send)
    body = b""; more = True
    while more:
        m = await receive(); body += m.get("body", b""); more = m.get("more_body", False)
    hdrs = {k.decode(): v.decode() for k, v in scope["headers"]}
    try: verify(SECRET, hdrs, body)
    except Exception: return await send_401(send)
    sent = False
    async def replay():
        nonlocal sent
        if not sent: sent = True; return {"type": "http.request", "body": body, "more_body": False}
        return await receive()   # lets the inner app see the client disconnect (cancellation)
    await inner(scope, replay, send)
```

### Inferences
- **Keep seen `webhook-id`s for at least the tolerance window plus clock skew.** Anything older is rejected by the timestamp check anyway. The brief says "never act twice", and storage is cheap, so keep them **permanently** in SQLite (`INSERT … ON CONFLICT DO NOTHING`).
- **Answer a duplicate `webhook-id` with the stored response, not an error.** The caller is retrying, so it should get the same result.
- **Order of checks:** read raw bytes, check the timestamp, check the signature, check `webhook-id` deduplication, then parse JSON. Do it in this order so attackers cannot use deduplication as an oracle and no parsing happens before authentication.
- **Inbound app webhooks (`approval.decided`, `refund.settled`) use the same verifier with their own secret.** They can arrive twice or out of order. Deduplicate on `webhook-id`, then apply each event to an order/refund state machine that only moves forward. Use payload `timestamp` or version to ignore stale events, and park an early event (e.g. `refund.settled` before the refund exists) for a later retry.
- **Return 2xx quickly and process asynchronously.** Senders time out at 15–30 s.

### Gaps
- I did not confirm whether retries of the same `webhook-id` carry a new `webhook-timestamp`. That matters for the replay-cache design, so test it against the actual sender.
- I did not open the TypeScript reference library source.

---

## Q3. Idempotency-Key draft, Stripe patterns, deterministic keys, concurrency, outbox/inbox for exactly-once effects

### Takeaway
The IETF draft is **-09** (datatracker, last updated 2026-11-21). The October 2026 revision is -08. It standardizes `Idempotency-Key` as an sf-string, an optional request **fingerprint**, and three errors: **400** for a missing key, **422** for a key reused with a different payload, and **409** while the original is still in progress. "Exactly-once effects" is really at-least-once delivery plus idempotent processing. Store the key, fingerprint, status and response in the **same transaction** as the state change, and pass deterministic keys downstream.

### Cited Findings
- **Draft status** [search snippets]:
  - draft-ietf-httpapi-idempotency-key-header-09 is the latest, last updated 2026-11-21, and expires 25 May 2027. Authors: Jena, Dalal, Tishkin.
  - -07 (October 2025) expired 2026-04-18. -08 (October 2026) revived it.
  - IETF 127 slides planned -09 and then WG Last Call.
  - — [datatracker -09](https://datatracker.ietf.org/doc/draft-ietf-httpapi-idempotency-key-header/09/); [IETF 127 slides](https://datatracker.ietf.org/meeting/127/materials/slides-127-httpapi-the-idempotency-key-http-header-field-00)
- **Draft -08 content** (22 Oct 2026) [opened]:
  - The header is an Item Structured Field whose value MUST be a String.
  - Keys MUST NOT be reused with a different payload. A UUID is recommended.
  - Resources MAY expire keys and SHOULD publish the expiry policy. No fixed retention is set.
  - The optional fingerprint can be a checksum of the whole payload or selected fields, or a digest.
  - Enforcement: process a first request normally. A retry after completion "respond[s] consistently with the original request's completion". A concurrent retry gets a conflict.
  - Errors are 400 (missing), 422 (reused with a different payload) and 409 (outstanding), with RFC 9457 problem details or a `Link rel="describedby"`.
  - Security: validate the key format; low-entropy keys can leak other clients' cached responses; use a **composite lookup key** of the client key plus server-known attributes such as the tenant.
  - Implementations listed include Stripe, Adyen and PayPal.
  - — [draft-08](https://www.ietf.org/archive/id/draft-ietf-httpapi-idempotency-key-header-08.html)
- **Stripe behavior** [**not opened**: the fetch of docs.stripe.com timed out; this is from prior knowledge]:
  - Stripe saves the resulting status code and body of the first request for a key, *including 500s*.
  - It compares the parameters of later requests and errors if they differ.
  - Keys can be pruned after ~24 h.
  - Requests that fail validation or conflict with a concurrent request are not saved.
  - Keys are up to 255 characters.
  - — [Stripe: Idempotent requests](https://docs.stripe.com/api/idempotent_requests) (verify)
- **Postgres pattern** [not opened]: Brandur's "Implementing Stripe-like Idempotency Keys in Postgres" describes an `idempotency_keys` table with request params, a locked_at column, a `recovery_point` for multi-step "atomic phases", and the stored response. Foreign calls are made between phases and keyed so they can be retried. — [brandur.org/idempotency-keys](https://brandur.org/idempotency-keys) (verify)
- **Transactional outbox and idempotent consumer** [not opened]: write the state change and an outbox row in one local transaction, and have a relay publish from the outbox. Consumers record processed message IDs in the same transaction as their effects. — [microservices.io: Transactional outbox](https://microservices.io/patterns/data/transactional-outbox.html); [Idempotent consumer](https://microservices.io/patterns/communication-style/idempotent-consumer.html) (verify)

### Inferences (implementation guidance)
- **One table covers the whole contract:**
  ```sql
  CREATE TABLE idem (
    scope TEXT, key TEXT,              -- e.g. ('submit_order', order_id) / ('deliver', request_id) / ('webhook', webhook-id)
    fingerprint TEXT NOT NULL,         -- sha256 of canonical JSON of the semantically relevant args
    status TEXT NOT NULL,              -- 'in_progress' | 'done' | 'failed_retryable'
    response_json TEXT, served_by_version TEXT, created_at, updated_at,
    PRIMARY KEY (scope, key));
  ```
  Claim a key with `INSERT … ON CONFLICT DO NOTHING RETURNING`:
  - If the insert succeeds, you own the work.
  - If the row exists with a different fingerprint, return a 422-equivalent tool error.
  - If it is `in_progress`, **wait or poll until it is done** and return that result. This beats a 409 here, because the contract says a duplicate "returns the first result".
  - If it is `done`, return `response_json` unchanged, including the original `served_by_version`.
- **`submit_order` (≤10 s).** Claim `('submit_order', order_id)`, insert the order and an outbox/job row in the same transaction, then return `{order_id, status:"accepted"}` immediately. A background worker drains the jobs. A second `submit_order` with the same `order_id` hits the primary key and gets back the same acknowledgement, so you get one order.
- **`deliver` (60–300 s).**
  - Claim `('deliver', request_id)` and record `served_by_version = $APP_VERSION` at claim time.
  - Run the work. Store the final response before you return it.
  - A duplicate that arrives during the work attaches to the same job and waits for it. A duplicate after completion gets the stored bytes, and no side effects run.
- **Deterministic downstream idempotency keys.** Derive them from business identity, never `uuid4()` at call time: `refund:{ticket_id}:{line_no}`, `pay:{order_id}:{step}`, or `sha256(f"{order_id}|{line}|{action}")[:32]`.
  - A crash and replay, or a blue/green version switch, then produces the **same** key, and the payment tool deduplicates.
  - Persist the key in the outbox row *before* calling the tool.
- **Concurrency.** Use SQLite in WAL mode with `BEGIN IMMEDIATE`, or Postgres `SELECT … FOR UPDATE` or an advisory lock on hash(key). SQLite is a single file and is fine for a local harness. Both blue and green must open the **same** file or database (see Q4).
- **Retention.** Keep everything for the whole shift or run; the volume is tiny. Do not expire `deliver` results while the grader might retry.

### Gaps
- I did not open the -09 diff, so changes since -08 are unknown. The datatracker says it is the newest revision.
- I did not verify Stripe and Brandur first-hand in this session; the Stripe fetch timed out.

---

## Q4. Blue-green with zero dropped requests for local processes

### Takeaway
In Fowler's 2010 design, two identical environments sit behind a router and the router flips. For a local harness, put a tiny reverse proxy in front of `blue:PORT_A` and `green:PORT_B`. The steps are: start green, health-check it, flip the proxy's upstream atomically for **new** requests, let blue **drain** its in-flight requests (up to the 300 s `deliver` limit plus margin), then stop blue. Both versions share one idempotency store, so a retried request does not repeat its side effect, whichever version gets it.

### Cited Findings
- **Fowler** [opened]:
  - Blue-green was published 1 March 2010 and updated 2015 with a database section.
  - "Two production environments, as identical as possible". You cut over by pointing the router at green, and roll back by switching the router back.
  - "Separate the deployment of schema changes from application upgrades": make the schema work with both versions first.
  - On in-flight transactions he suggests feeding transactions to both environments or a read-only period. He does not cover connection draining in detail.
  - — [martinfowler.com/bliki/BlueGreenDeployment.html](https://martinfowler.com/bliki/BlueGreenDeployment.html)
- **The stateless MCP core removes session affinity** [opened]: "Any request can reach any server instance behind a round-robin balancer without shared storage." — [MCP blog](https://blog.modelcontextprotocol.io/posts/2026-07-28/)
- **SSE through proxies** [opened]: set `X-Accel-Buffering: no` and send keep-alive comment lines. — [Streamable HTTP](https://modelcontextprotocol.io/specification/2026-07-28/basic/transports/streamable-http.md)

### Inferences (practical recipe; proxy specifics **not opened** in this session)
- **Topology.** The public entry, `$PORT` or the tunnel, goes to the **proxy**, which forwards to the `active` upstream. Blue and green run on internal ports such as 127.0.0.1:9001 and 9002, both pointed at the same `STATE_DB` and with different `APP_VERSION` values.
- **Proxy choice:**
  - (a) Caddy, using the admin API to swap upstreams. Caddy drains old connections on config reload.
  - (b) nginx with `nginx -s reload`. Old workers finish in-flight requests, and `worker_shutdown_timeout` caps how long.
  - (c) A ~60-line Python/aiohttp or Starlette proxy that holds `active_upstream` in a variable and has an `/admin/switch` endpoint. This is the most transparent to graders and is easy to log ("request X served by green").
  - Whichever you pick, disable response buffering for SSE and set the upstream read timeout above 300 s.
- **Switch sequence:**
  1. Start green.
  2. Poll `GET /healthz`, which checks the DB, the secrets and the world MCP connection, plus a synthetic `describe` call, until healthy.
  3. Set the proxy to send **new** requests to green. A request already proxied to blue stays on blue's connection, so it is pinned to one version by construction.
  4. Tell blue to stop accepting (`SIGTERM`; with uvicorn, graceful shutdown waits for open requests; `--timeout-graceful-shutdown 330`) and keep its background workers running until their jobs finish or checkpoint.
  5. When blue's in-flight count reaches 0, stop it.
  6. To roll back, flip the pointer again.
- **Background jobs across versions.** Workers claim jobs with a lease (`UPDATE jobs SET owner=?, lease_until=? WHERE id=? AND (owner IS NULL OR lease_until<now)`). Each external effect uses the deterministic idempotency key, so a job blue started and green resumes cannot pay twice.
- **Version attribution.** Each process sets `APP_VERSION` (git SHA or semver). `deliver` stores `served_by_version` at claim time, and the proxy also adds a response header (e.g. `X-Served-By`) for logs.
- **Relay transport variant.** With long-polling there is no inbound router. Old and new **both** poll the inbox. Use a claim or lease on each message id (or the shared idempotency table) so exactly one processes it. For the cutover: green starts polling, then blue stops polling and finishes its current items. Nothing is dropped because unclaimed messages stay in the inbox.
- **Schema.** Follow Fowler. Any DB migration must be backward-compatible (add columns only) so blue and green can share the store.

### Gaps
- I did not open Caddy, nginx or uvicorn graceful-shutdown docs in this session; the flags named above need verifying.
- I found no authoritative source on "zero-drop" switching for local processes specifically. The recipe is engineering inference.

---

## Q5. Prompt injection for a money-moving app

### Takeaway
No prompt-level filter is reliable. The defense has to be **architectural**:
- The LLM only **extracts structured fields** (intent, amount, line references) from customer text. It runs with no tools, or only a schema-constrained output.
- **Deterministic code** decides whether and how much money moves, using policy limits and system-of-record data.
- Untrusted text never chooses which tool is called or with what amount.

### Cited Findings
- **Lethal trifecta** [opened]:
  - The dangerous combination is access to private data, plus exposure to untrusted content, plus the ability to communicate externally.
  - "LLMs are unable to reliably distinguish the importance of instructions based on where they came from."
  - A guardrail claiming to catch 95% of attacks would be "very much a failing grade".
  - "We still don't know how to 100% reliably prevent this."
  - MCP encourages mixing tools, which can assemble the trifecta.
  - Asking the model to ignore malicious instructions isn't reliable.
  - — [Willison, 16 Jun 2025](https://simonwillison.net/2025/Jun/16/the-lethal-trifecta/)
- **Design patterns paper** [opened, via Willison]: Beurer-Kellner et al. 2025, *Design Patterns for Securing LLM Agents against Prompt Injections* (arXiv:2506.08837). Its principle: once an agent has ingested untrusted input, "it must be constrained so that it is impossible for that input to trigger any consequential actions." It names six patterns:
  1. **Action-Selector.** The model picks from fixed actions and never sees their outputs.
  2. **Plan-Then-Execute.** Plan before untrusted content is seen.
  3. **LLM Map-Reduce.** Sub-agents return constrained results, e.g. a boolean.
  4. **Dual LLM.** A privileged LLM handles only symbolic variables; a quarantined LLM reads the untrusted text.
  5. **Code-Then-Execute.** CaMeL-style DSL with taint tracking.
  6. **Context-Minimization.** Drop untrusted text from context once it is used.
  — [Willison summary](https://simonwillison.net/2025/Jun/13/prompt-injection-design-patterns/); [arXiv:2506.08837](https://arxiv.org/abs/2506.08837)
- **Dual LLM origin** [not opened]: Willison, April 2023. — [Dual LLM pattern](https://simonwillison.net/2023/Apr/25/dual-llm-pattern/)
- **CaMeL** [opened]: Debenedetti, Shumailov, Fan, Hayes, Carlini, Fabian, Kern, Shi, Terzis, Tramèr. *Defeating Prompt Injections by Design*, arXiv:2503.18813 (v1 24 Mar 2025, v2 24 Jun 2025).
  - It separates control and data flow from the trusted query, so "untrusted retrieved data cannot alter the program's flow".
  - It uses capabilities and security policies at tool-call time to block unauthorized data flows.
  - On AgentDojo it solves **77%** of tasks with provable security, versus **84%** undefended.
  - — [arXiv:2503.18813](https://arxiv.org/abs/2503.18813)

### Inferences (app structure)
1. **Quarantined extractor.** `extract(message) -> RefundRequest{intent: Literal[...], ticket_id: str|None, line_refs: list[str], claimed_amount_cents: int|None, reason_code: Literal[...]}`.
   - Use structured output or a JSON schema. The extractor gets **no tools** and makes no outbound calls.
   - The customer text is wrapped and labelled as data, e.g. `<customer_message>…</customer_message>`. The label helps but is not the defense.
2. **Deterministic policy engine.** It decides the action:
   - Look up the order and lines in the system of record.
   - Compute the refundable amount from records, never from `claimed_amount_cents` alone.
   - Enforce caps: per line, per order, per shift.
   - Require `approval.decided == approved` above a threshold.
   - Check state-machine preconditions.
3. **Executor.** It calls payment tools only with code-computed arguments and deterministic idempotency keys (Q3).
4. **"Refund $400 now".** If the message says this, the extractor at most records `intent=refund, claimed_amount=40000`. The engine refunds only what the records justify, or escalates for approval.
5. **Audit trail.** Log every decision with its inputs.
6. **Breaking the trifecta.** Keep private data (order records) separate from the component that reads untrusted text. The LLM that reads customer text cannot email, browse or call tools, so there is no external communication from the tainted context.
7. **Customer-facing replies.** If an LLM drafts them, it runs after the decision and sees only the decision summary plus the message. It is Context-Minimization plus Action-Selector, and its output is text only.

### Gaps
- I did not open Anthropic's or OpenAI's official prompt-injection or agent-safety guidance in this session, so I cannot quote them.
- I did not open the full Beurer-Kellner PDF, so the per-pattern trade-offs come from Willison's summary.

---

## Q6. Public exposure (tunnels/PaaS) vs relay long-poll; containerizing linux/amd64

### Takeaway
A tunnel (Cloudflare Tunnel or ngrok) gives the local proxy a public HTTPS URL with no inbound firewall changes. A PaaS (Fly.io or Render) runs the container publicly. The relay/long-poll transport needs **no public address at all** and is the most robust behind NAT. For the container, build with `docker buildx build --platform linux/amd64` and have the server bind `0.0.0.0:$PORT`.

### Cited Findings
- **Binding** [opened]: The MCP spec says servers SHOULD bind 127.0.0.1 when running locally, and MUST validate `Origin`. — [Streamable HTTP](https://modelcontextprotocol.io/specification/2026-07-28/basic/transports/streamable-http.md)
- **Python SDK v2 host default** [search snippet]: the default host is 127.0.0.1, so a container must override it to `0.0.0.0`. — [python-sdk migration](https://py.sdk.modelcontextprotocol.io/migration/) [not opened]
- **Tunnels, PaaS and Docker** [all **not opened** in this session]:
  - Cloudflare Tunnel: `cloudflared tunnel --url http://localhost:8080` gives a quick trycloudflare URL; named tunnels give stable hostnames. — [Cloudflare Tunnel docs](https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/)
  - ngrok: `ngrok http 8080`. — [ngrok docs](https://ngrok.com/docs)
  - Fly.io and Render inject or route `PORT`/`internal_port`.
  - Docker multi-platform builds: `docker buildx build --platform linux/amd64 -t harness:VER --load .` — [Docker multi-platform builds](https://docs.docker.com/build/building/multi-platform/)

### Inferences
- **Dockerfile sketch:**
  ```dockerfile
  FROM --platform=linux/amd64 python:3.12-slim
  WORKDIR /app
  COPY pyproject.toml uv.lock ./
  RUN pip install uv && uv sync --frozen --no-dev
  COPY . .
  ENV PORT=8080 APP_VERSION=dev
  EXPOSE 8080
  CMD ["sh","-c","uv run uvicorn harness.app:app --host 0.0.0.0 --port ${PORT} --timeout-graceful-shutdown 330"]
  ```
  - Use `--platform linux/amd64` with buildx when building on an Apple Silicon Mac. Check it with `docker inspect --format '{{.Architecture}}'`.
  - Put the SQLite DB on a volume. That is also how two containers (blue and green) share it.
- **Tunnels and long calls.** Tunnels and PaaS proxies may have idle timeouts that are shorter than a 300 s `deliver`. SSE keep-alive comments every ~15 s prevent idle drops. Free quick tunnels can also change URL on restart. For blue-green, point the tunnel at the **proxy**, not at blue or green directly, so the public URL never changes during a switch.
- **When to use the relay.** It is the fallback when no tunnel is allowed. The harness loop is: `GET inbox?wait=30` → for each message: verify the signature (same Standard Webhooks check, if the relay forwards the headers), claim the ID in the idempotency table, dispatch to the same handler functions as the MCP tools, then POST the result back. Keep the transport adapters thin, with one shared core.
- **Origin check.** It applies to browser-originated requests. Server-to-server calls usually send no `Origin`, so allow a missing `Origin` and reject only one that is present and invalid, per the spec wording.

### Gaps
- I did not open any Cloudflare, ngrok, Fly, Render or Docker docs in this session. The commands are standard but unverified here, and so are idle timeouts and free-tier limits.

---

## Implications for our harness (recommended runtime design)

**Stack:** Python 3.12, `mcp` v2.x (pin the exact version after checking PyPI; it has `MCPServer` and `streamable_http_app()`), Starlette/uvicorn, SQLite in WAL mode (shared file), `standardwebhooks`, or the 15-line verifier above. Reasons:
- It serves both 2026-07-28 and 2025-era clients from one app.
- It is the same language as the extraction and LLM code.
- A TypeScript alternative is `@modelcontextprotocol/server` with `createMcpHandler`. Remember that 2026-07-28 is opt-in in TS v2.

**Layout:**
```
[grader / world] --HTTPS--> tunnel or $PORT --> [switch proxy :PORT] --> blue :9001 (APP_VERSION=A)
                                                        \--> green :9002 (APP_VERSION=B)
                                         both --> shared state.db (idem, orders, jobs, outbox, webhook_ids)
relay mode: blue/green both long-poll inbox; claims via same idem table
```

**Request path, per process:**
1. An ASGI middleware buffers the raw body. It checks the Standard Webhooks timestamp (±300 s), verifies the v1 HMAC with constant-time comparison (several signatures allowed, for rotation), and checks the `webhook-id` dedup table. A duplicate gets the stored response. Only then does the request reach the MCP app.
2. The MCP app is `MCPServer("delivery-harness")` with four tools:
   - `describe`: static, cacheable.
   - `submit_order(order_id, …)`: claim `('submit_order', order_id)`, write the order and job in one transaction, return within 10 s.
   - `order_status(order_id)`: read only.
   - `deliver(request_id, …)`: claim `('deliver', request_id)`, record `served_by_version`, run or attach to a durable job, stream progress or keep-alives, persist the result before returning, and replay the stored result on any duplicate.
3. Fingerprint mismatch on a reused key returns a tool error (the 422 semantics). An in-progress duplicate waits for the first result instead of starting new work.

**Side effects:** Use an outbox or jobs table with leased workers. Every payment or refund call carries a deterministic idempotency key such as `refund:{ticket}:{line}`, written to the DB before the call. Inbound `approval.decided` and `refund.settled` go through the same verifier, are deduplicated on `webhook-id`, and are applied to forward-only state machines. Stale events are ignored; early events are parked.

**Calling the world MCP server:** Use the SDK `Client` over Streamable HTTP with `Authorization: Bearer $WORLD_TOKEN` (check the v2 header API). Handle both eras: a 2026 server takes per-request `_meta` and headers; a 2025 server takes `initialize` plus `Mcp-Session-Id`. Wrap every world mutation in the same idempotency discipline.

**Blue-green:** A custom ~60-line async proxy, or Caddy. The sequence is:
1. Start green.
2. Wait for `/healthz` plus a synthetic `describe`.
3. Flip the pointer for new requests.
4. Send blue `SIGTERM` with a graceful timeout of at least 330 s, and keep its workers running until jobs finish or their leases expire.
5. Stop blue.

No session affinity is needed on the 2026 path. Shared SQLite plus deterministic keys stop double effects across versions. Schema changes are additive only.

**Prompt injection:** Use the Dual-LLM / Action-Selector pattern. The LLM extracts typed fields only, with no tools. A deterministic policy engine computes amounts from records, applies caps and approval thresholds, and is the only component that calls payment tools. Customer text never reaches the component that decides money. Log decisions with their inputs.

**Packaging:** `docker buildx build --platform linux/amd64`, serving `0.0.0.0:$PORT` (override the SDK's 127.0.0.1 default). Mount `state.db` on a volume. Set `APP_VERSION` via a build arg or environment variable. Send SSE keep-alives every ~15 s so tunnels and proxies don't kill 300 s `deliver` calls.

**Verify before building:**
- The exact `mcp` v2 version, the client header and auth API, and the DNS-rebinding/allowed-hosts settings.
- The current `standardwebhooks` version, and whether retries carry a new timestamp.
- The tunnel's idle timeout.
- Uvicorn graceful-shutdown behaviour with open SSE streams.
