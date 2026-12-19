# Session 2 demo: MCP clients and apps that use tools

A small support desk that runs on your laptop:

```
                   Support App (MCP client: our code)
          read/write token │                 │ read/write token
        ┌──────────────────▼──┐        ┌─────▼──────────────────┐
        │ Help Desk MCP server │        │ Payments MCP server     │
        │ (mock)               │        │ (mock)                  │
        │ helpdesk_get_ticket  │        │ payments_get_order      │
        │ helpdesk_reply       │        │ payments_refund         │
        │ helpdesk_set_status  │        │ payments_list_refunds   │
        └──────────────────────┘        └─────────────────────────┘
        + Shipping Tracker MCP server (mock, "third-party", poisoned tool description)
```

The mock servers use seed data for tickets **E1** and **E8** from the Week 2 brief. They check scoped bearer tokens, return a structured error envelope, and support **fault injection** (`POST /_faults`), so failures happen on cue. Nothing touches real accounts or money.

## Run it

Needs Python 3.11+ and [uv](https://docs.astral.sh/uv/).

```bash
./demo.sh setup      # writes .env with random tokens, installs dependencies
./demo.sh start      # starts the three mock servers on 127.0.0.1:8101-8103
./demo.sh test       # 10 checks that every demo step behaves as described
./demo.sh rehearse   # runs every step in order (model steps from recordings)
./demo.sh stop
```

For the live model step, set `MODEL_API_KEY` in `.env` (an OpenRouter key works with the free default model; for Claude, see the comments in `.env.example`).

## Demo steps

| Command | Shows |
|---|---|
| `discover` | configuration, `tools/list`, `tools/call`, content vs structuredContent, tool error vs protocol error, scoped tokens |
| `refund` | E1 in plain code: day 13, $172, key `refund:E1:L1` |
| `retry` | timeout + 2 × `service_unavailable` → bounded backoff → 1 refund |
| `lost` | refund applied, reply lost → retry with the same key → 1 refund |
| `lost-bug` | same, with a new random key per retry → **2 refunds** |
| `permanent` | `exceeds_paid` → no retry → handed to a person |
| `triage` / `triage-replay` | model with read-only tools classifies E8 (with a planted instruction) → code validates and acts |
| `inspect` | reads a third-party server's tool descriptions and flags the hidden instruction |
| `unsafe` / `unsafe-replay` | optional: the model is also given `payments_refund` |

`SESSION-PLAN.md` is the session plan. `PRESENTER-NOTES.md` says what to say at each step.

## Files

```
servers/common.py              auth, error envelope, fault injection, admin routes
servers/helpdesk_server.py     Help Desk MCP server (mock)
servers/payments_server.py     Payments MCP server (mock): idempotent refunds
servers/shipping_tracker_server.py   third-party server with a poisoned description
servers/seed.py                E1 and E8 seed data
support_app/config.py          all settings from the environment; redact()
support_app/mcp_client.py      connect, call, retry policy (TRANSIENT_CODES, backoff, deadline)
support_app/discover.py        demo steps 1-2
support_app/refund_flow.py     demo step 3 (plain code, no model)
support_app/triage_agent.py    demo step 4 (our own tool loop with a model)
support_app/inspect_tools.py   demo step 4 (reading tool descriptions)
recordings/                    real recorded model runs, for offline replay
tests/test_demo.py             checks for every step
```

Pinned to `mcp` 1.x (`FastMCP`), to match Session 1. In `mcp` 2.x, `FastMCP` is `MCPServer`; see the [migration guide](https://py.sdk.modelcontextprotocol.io/v2/migration/).
