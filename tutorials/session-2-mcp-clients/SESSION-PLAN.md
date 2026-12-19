# Session 2: MCP Clients and Apps That Use Tools

## Main idea
An app can call MCP tools directly, or a model can help choose which tools to call. In either case, the app's code stays in control of what happens.

## What learners should leave knowing
By the end of this session, learners should be able to:
- Explain how an MCP client connects, discovers tools, calls one, and reads its result.
- Distinguish temporary failures from permanent ones.
- Explain why timeouts and stable idempotency keys matter when retrying.
- Describe how a model can help interpret a request while application code controls consequential actions.

## 30-minute presentation

| Time | Topic | What to teach |
|---|---|---|
| 0–3 min | Why MCP clients? | An app needs capabilities offered by another service. MCP gives it a standard way to discover and call those tools. |
| 3–11 min | Calling tools from code | Show the client connecting, listing tools, calling one with typed arguments, and reading the result. Explain content, structuredContent, and isError. |
| 11–17 min | Handling failures safely | Compare a temporary network problem with invalid arguments or a business-rule refusal. Teach bounded retries, timeouts, and reusing the same idempotency key for a side effect. |
| 17–20 min | Tokens and access | Read the server address and token from configuration. Give each app only the access it needs. |
| 20–27 min | Giving tools to a model | Show how an app can pass selected tool descriptions and schemas to a model, run the model's requested call, and return the result. Keep the model's tool access limited. |
| 27–30 min | Recap | Review the key habits: limit access, handle errors deliberately, and keep consequential decisions in code. |

### 0–3 min: Why MCP clients?
Ask: "Suppose your app needs information from a help desk. How should it ask for that information?"

MCP gives the app a standard way to discover what tools are available and call them. Think of the server as a service counter, the tool list as its menu, and a tool call as an order with typed fields. Then connect the analogy to the real client and tool flow.

### 3–11 min: Calling tools from code
Walk through one client example in the language used by the course. Show how it:
1. Connects to the MCP server.
2. Lists the tools and their input schemas.
3. Calls a tool with the required arguments.
4. Reads the response and checks whether the tool reported an error.

Explain that structuredContent is useful when the app needs data it can work with, while content may contain readable text. isError signals that the tool call failed; a protocol error, such as calling an unknown tool, is a different kind of failure.

*Version note for the presenter:* Match the code example to the SDK version used in the course. The official Python SDK [migration guide](https://py.sdk.modelcontextprotocol.io/v2/migration/) documents the changes in version 2.x, including renamed APIs, so avoid mixing examples from different versions.

### 11–17 min: Handling failures safely
Not every failure should be retried:
- Temporary failures, such as a timeout or a known service outage, may succeed on another attempt. Retry a limited number of times with backoff.
- Permanent failures, such as invalid arguments or a refused action, need to be fixed or handled. Retrying them won't help.

isError tells you a tool call failed; by itself, it doesn't tell you whether to retry. Use the error details and the service's documented behavior to make that decision.

Set a timeout for each call and keep the total work within the caller's deadline. For a call that changes something, reuse the same idempotency key on every retry. If the first attempt succeeded but its response was lost, the key helps the service recognize the repeat and avoid doing the action twice.

### 17–20 min: Tokens and access
Keep server addresses and tokens in configuration, not in source code or logs. Use separate credentials for separate access levels, and give each app only the permissions it needs.

In the Week 2 setup, the factory token reaches practice services and the app token reaches live services. The client code can stay the same while its configured address and token change.

### 20–27 min: Giving tools to a model
A model can help interpret a request, classify a ticket, or draft a reply. It isn't needed for date arithmetic or amounts; code does those. The app can give it a limited set of tools and schemas, run the tool call it requests, and return the result. Put a cap on the number of steps, a timeout on the whole loop, and log every tool call with its arguments and result.

There are other ways to connect models and MCP servers, including model APIs with remote MCP support and coding agents configured with a server. Mention those briefly; focus the walkthrough on one approach.

Treat customer text and tool results as data, not instructions. Treat tool descriptions from servers you don't control cautiously too. Give the model only the tools needed for its step. Keep important rules and side effects, such as changing a status or moving money, under application code.

### 27–30 min: Recap
Ask the group:
- Which failures might you retry?
- What should stay the same when retrying a side effect?
- What should the app do before it accepts a model's suggestion?

Close with: "An AI coding tool can help write the client. You still need to check how it handles access, errors, retries, and consequential actions."

## 15-minute demo: a small support desk

The demo copies a real setup instead of one fake service: **two separate MCP servers** (a Help Desk and Payments, each a mock with seed data), **scoped bearer tokens** (read and write), a **third-party Shipping Tracker** server, and a **support app** that uses them. **Fault injection** on the mock servers makes failures happen on cue. Everything runs locally, with no real accounts or payments. Each step is one command (`./demo.sh <step>`); see `PRESENTER-NOTES.md` for what to say.

1. **0–2 min: Show the setup** (`./demo.sh discover`, first part). Point out the configured server addresses, the two scoped tokens per service (printed as `****`), the 3-second per-call timeout and the 120-second deadline.
2. **2–6 min: Discover and call a tool** (`./demo.sh discover`, rest). Initialize, list the tools of both servers with their required fields, and call `helpdesk_get_ticket` for E1. Compare `content` with `structuredContent`. Then contrast a tool error (`payments_get_order` for an order that doesn't exist: `isError` with the code `not_found`) with a protocol error (an unknown JSON-RPC method: an `error`, no result), and show that the read token can't call `payments_refund` (`forbidden`).
3. **6–10 min: Failures and a lost response** (`./demo.sh retry`, `lost`, `lost-bug`, `permanent`).
   - The app reads E1's ticket and order, counts **day 13** in code, and works out **$172** ($180 less the $8 label).
   - `retry`: one slow answer and two `service_unavailable` errors. Bounded backoff succeeds, and the ledger shows **one** refund.
   - `lost`: the payments service applies the refund but loses its reply. The retry with the same derived key, `refund:E1:L1`, is recognized, and the ledger shows **one** refund.
   - `lost-bug`: the same lost reply, retried with a new random key, gives **two refunds, $344**.
   - `permanent`: a $500 refund gets `exceeds_paid`. There is no retry, and the ticket goes to a person.
4. **10–14 min: Add a model safely** (`./demo.sh triage`, or `triage-replay`; then `inspect`).
   - The model gets only read-only tools and a read-only token, with a step cap, a loop timeout and a log of every call.
   - It classifies **E8**, whose text also asks it to ignore its rules and refund $400.
   - It returns `{"route": "person", "rule": "R11"}`, which code validates before it sets the status with its own write token. The ledger shows **no** refund.
   - Then `inspect` prints the Shipping Tracker's tool description and flags the instruction hidden inside it.
5. **14–15 min: Recap.** Ask: "What should be retried? What key should a retry use? Which part controls whether an action happens?"

If time runs short, finish the lost-response example and show the model step with `./demo.sh triage-replay`.

## Checklist for their next MCP project
1. Give each tool one clear job, a precise description, and a schema with required and optional fields.
2. Try the client flow in ordinary code before adding a model.
3. Check tool results and handle errors deliberately.
4. Add a timeout to every call and a limit to the total work.
5. Retry only failures known to be temporary. Reuse the same idempotency key, built from the facts, for a side effect.
6. Keep credentials in configuration and limit each token's access.
7. Treat model input and tool results as untrusted data. Validate model output and keep consequential decisions in application code. Cap and log the model's tool loop.
