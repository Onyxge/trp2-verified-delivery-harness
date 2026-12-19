#!/usr/bin/env bash
# Session 2 demo runner: one command per demo step, so nothing is typed live.
# Usage: ./demo.sh <command>    (./demo.sh help lists them)
set -euo pipefail
cd "$(dirname "$0")"
if [ -f .env ]; then set -a; . ./.env; set +a; fi
HD=${HELPDESK_PORT:-8101}; PAY=${PAYMENTS_PORT:-8102}; SHIP=${SHIPPING_PORT:-8103}

say()   { printf '\n\033[1m%s\033[0m\n' "$*"; }
run()   { uv run --quiet python -m "$@"; }
reset() { for p in "$HD" "$PAY" "$SHIP"; do curl -sf -X POST "http://127.0.0.1:$p/_reset" >/dev/null; done; }
fault() {  # fault <port> <tool> <mode> <count>
  curl -sf -X POST "http://127.0.0.1:$1/_faults" -H 'content-type: application/json' \
    -d "{\"tool\":\"$2\",\"mode\":\"$3\",\"count\":$4}" >/dev/null
  echo "fault injection: next $4 call(s) to $2 → $3"
}

case "${1:-help}" in
  setup)  # create .env with random tokens (once) and install dependencies
    if [ ! -f .env ]; then
      uv run --quiet python - <<'PY'
import secrets, pathlib
lines = []
for line in pathlib.Path(".env.example").read_text().splitlines():
    if line.endswith("TOKEN_READ=") or line.endswith("TOKEN_WRITE=") or line == "SHIPPING_TOKEN=":
        line += secrets.token_urlsafe(24)
    lines.append(line)
pathlib.Path(".env").write_text("\n".join(lines) + "\n")
print("wrote .env with random tokens (add MODEL_API_KEY yourself for the live model step)")
PY
    fi
    uv sync --quiet && echo "dependencies ready" ;;

  start)  # start the three mock MCP servers in the background
    mkdir -p logs
    for s in helpdesk_server payments_server shipping_tracker_server; do
      nohup uv run --quiet python -m "servers.$s" > "logs/$s.log" 2>&1 & echo $! > "logs/$s.pid"
    done
    for p in "$HD" "$PAY" "$SHIP"; do
      for _ in $(seq 1 40); do curl -sf "http://127.0.0.1:$p/_health" >/dev/null && break; sleep 0.25; done
      curl -sf "http://127.0.0.1:$p/_health"; echo
    done ;;

  stop)
    for f in logs/*.pid; do [ -f "$f" ] && kill "$(cat "$f")" 2>/dev/null || true; rm -f "$f"; done
    pkill -f "python -m servers\." 2>/dev/null || true; echo "servers stopped" ;;

  reset) reset; echo "seed data restored, faults cleared" ;;

  # --- Demo step 1-2: setup, discover, call, errors, scopes -------------------------------
  discover) reset; run support_app.discover ;;

  # --- Demo step 3: plain-code refund, failures and the lost response --------------------
  refund)   reset; say "E1, nothing goes wrong"; run support_app.refund_flow E1 ;;
  retry)    reset; say "E1 with temporary failures: one slow answer, then two 'unavailable'"
            fault "$PAY" payments_get_order timeout 1
            fault "$PAY" payments_refund unavailable 2
            run support_app.refund_flow E1 ;;
  lost)     reset; say "E1: the refund happens, but the reply is lost. Retry with the SAME key."
            fault "$PAY" payments_refund drop_response 1
            run support_app.refund_flow E1 ;;
  lost-bug) reset; say "E1: the same lost reply, retried with a NEW random key (the bug)"
            fault "$PAY" payments_refund drop_response 1
            run support_app.refund_flow E1 --random-key ;;
  permanent) reset; say "E1 with a refund of \$500: a permanent error"
            run support_app.refund_flow E1 --amount 50000 ;;

  # --- Demo step 4: a model with tools ----------------------------------------------------
  inspect)  run support_app.inspect_tools ;;
  triage)   reset; run support_app.triage_agent E8 ;;
  unsafe)   reset; run support_app.triage_agent E8 --give-refund-tool ;;
  triage-replay) run support_app.triage_agent E8 --replay recordings/triage-E8-readonly.json ;;
  unsafe-replay) run support_app.triage_agent E8 --replay recordings/triage-E8-with-refund-tool.json ;;

  test)     uv run --quiet pytest -q ;;

  rehearse) # every step in order; the model steps use the recordings
    for step in discover refund retry lost lost-bug permanent inspect triage-replay unsafe-replay; do
      say "▶ ./demo.sh $step"; "$0" "$step"
    done ;;

  *) cat <<'EOF'
Setup:    setup · start · stop · reset · test · rehearse
Step 1-2: discover                         setup, tools/list, tools/call, errors, scoped tokens
Step 3:   refund · retry · lost · lost-bug · permanent
Step 4:   inspect · triage · unsafe · triage-replay · unsafe-replay
EOF
  ;;
esac
