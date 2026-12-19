#!/usr/bin/env bash
# Open a Cloudflare quick tunnel to the front door (no account or domain needed).
# Leave this running for the whole Sim Hours run: the address changes on every restart,
# and then the endpoint in Sim Hours must be updated (decision D-005).
set -euo pipefail
PORT="${PORT:-8000}"
echo "Tunnelling https://<random>.trycloudflare.com -> http://localhost:${PORT}"
echo "Register the printed address WITH /mcp at the end, e.g. https://abc-def.trycloudflare.com/mcp"
exec cloudflared tunnel --no-autoupdate --url "http://localhost:${PORT}"
