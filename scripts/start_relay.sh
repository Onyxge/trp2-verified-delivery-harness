#!/usr/bin/env bash
# Start the harness over the relay with the free models and their fallbacks (P-019).
# Secrets come from ~/.config/trp2-harness/secrets.env, never from the repository.
set -euo pipefail
cd "$(dirname "$0")/.."
set -a; . "$HOME/.config/trp2-harness/secrets.env"; set +a
unset HARNESS_PUBLIC_URL
export PORT="${PORT_OVERRIDE:-8766}" HOST=127.0.0.1 HARNESS_TRANSPORT=relay HARNESS_DELIVER_BUDGET_S=50
export SIMHOURS_MODEL_ANTHROPIC_BASE_URL=https://openrouter.ai/api
export SIMHOURS_MODEL_ANTHROPIC_API_KEY="$SIMHOURS_MODEL_OPENAI_API_KEY"
export HARNESS_DESK_MODEL="${HARNESS_DESK_MODEL:-nvidia/nemotron-3-ultra-550b-a55b:free}"
export HARNESS_DISCOVERY_MODEL="${HARNESS_DISCOVERY_MODEL:-z-ai/glm-5.3:free}"
export HARNESS_MODEL_FALLBACKS="${HARNESS_MODEL_FALLBACKS:-nvidia/nemotron-3-ultra-550b-a55b:free,z-ai/glm-5.3:free,google/gemma-4-31b-it:free}"
export HARNESS_LLM_PARALLEL=4
# local-only operator routes (/admin/retry, /admin/kill) need this token; it never leaves the machine
[ -f var/state/admin_token ] && export HARNESS_ADMIN_TOKEN="$(cat var/state/admin_token)"
exec uv run python -m harness
