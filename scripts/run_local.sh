#!/usr/bin/env bash
# Start the harness front door on this machine (port 8000).
# Secrets come from ~/.config/trp2-harness/secrets.env, never from the repo.
set -euo pipefail
cd "$(dirname "$0")/.."
SECRETS="${HOME}/.config/trp2-harness/secrets.env"
PORT_OVERRIDE="${PORT:-}"   # a PORT given on the command line wins over secrets.env
if [[ -f "$SECRETS" ]]; then
  set -a; source "$SECRETS"; set +a
else
  echo "No $SECRETS found; see PREREQUISITES.md" >&2
fi
export HOST="${HOST:-127.0.0.1}" PORT="${PORT_OVERRIDE:-${PORT:-8000}}"
exec uv run python -m harness
