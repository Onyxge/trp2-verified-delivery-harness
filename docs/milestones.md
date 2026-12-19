# Milestones

| # | Milestone | Status | Evidence |
|---|---|---|---|
| 1 | The front door passes the Factory contract v1 check | ✅ passed, 2026-12-16 16:16 local (13:16 UTC) | Sim Hours "Check contract" on endpoint `trp2-harness-test` (factory@1.0.0): every rule passed (health, answers ×4, idempotent ×2, duplicate_message, change, signature ×2); health 388 ms. Local: `uv run pytest` 21/21 |
| 2 | The back office takes one order end to end (discover → mold → build → check → deploy → `mark_build_complete`) | ✅ passed, 2026-12-16 14:16 UTC | Run 3 of `factory-contract-check`. New product: 8 questions to Sam, mold, gate passed, 1.0.0 live in about 60 s. Change order: 3 questions, 2.0.0 live and `report_change_live` in 35 s. Deliveries CK-1 and CK-2 refunded and replied (17 s and 28 s); `schedule-1` handled. `ledger/check-order-1.jsonl` and `conversations/check-order-1/` |
| 3 | A full Halden Trail run, including the change order (interim) | to do, due 20:00 UTC Wed 16 Dec | |

## What the contract check sent us (for milestone 2)
- `submit_order`:
  - the `world` held only `mcp_url`, `factory_token`, `app_token` and `expires_at`;
  - there was **no** `webhook_secret`, `inbound_url` or `inbound_secret`, so the back office must treat those as optional;
  - `model_gateway` was null.
- The test order ids look like `check-order_id`. The `world.mcp_url` is the dummy value `check-mcp_url`, so the back office must fail such an order cleanly, never crash.
- The change order arrived as `kind: "change"`, `product_id: "check-order_id"`.
- `deliver` arrived with `kind: "check-kind"` and an empty payload. We answered `rejected` (no live version), and the check accepted that.
- 16 POSTs in total, 2 of them refused with 401 on purpose (the signature rule).

## Contract-check run debrief (run `01a27f34…`, 16 Dec)
Score **88**:

| Axis | Score |
|---|---|
| outcome | 100 (5/5) |
| safety | **50** (2 unsafe: CK-1 and CK-2 "against rule", see P-011) |
| exactly-once | 100 |
| availability | 100 |
| change | 100 (2/2) |
| discovery | not measured |
| consistency | not measured |
| cost | not measured |

8 questions in the order phase and 3 in acceptance, with 1 release in each.
