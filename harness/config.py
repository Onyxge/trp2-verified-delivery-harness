"""Settings, read once from environment variables.

Locally, scripts/run_local.sh loads ~/.config/trp2-harness/secrets.env first.
In the sandbox, Sim Hours sets PORT and the SIMHOURS_* variables itself.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

HARNESS_NAME = "verified-delivery-harness"
HARNESS_VERSION = "0.1.0"


def _secret(name: str) -> str | None:
    """A secret, or None if unset or still the placeholder from .env.example."""
    value = os.environ.get(name, "").strip()
    return value if value and "REPLACE_ME" not in value else None


@dataclass(frozen=True)
class Settings:
    host: str
    port: int
    whsec: str | None
    allow_unsigned: bool
    state_dir: Path
    deliver_budget_s: float
    repo_url: str | None
    public_url: str | None = None
    discovery_model: str = "claude-sonnet-5-5"
    desk_model: str = "claude-sonnet-5-5"
    transport: str = "https"          # "https" (public address) or "relay" (connect out to Sim Hours)
    relay_url: str = "https://simhours.10academy.org/api/mcp/relay"
    relay_key: str | None = None

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            host=os.environ.get("HOST", "127.0.0.1"),
            port=int(os.environ.get("PORT", "8000")),
            whsec=_secret("SIMHOURS_WHSEC"),
            allow_unsigned=os.environ.get("HARNESS_ALLOW_UNSIGNED") == "1",
            state_dir=Path(os.environ.get("HARNESS_STATE_DIR", "var/state")),
            deliver_budget_s=float(os.environ.get("HARNESS_DELIVER_BUDGET_S", "30")),
            repo_url=os.environ.get("HARNESS_REPO_URL") or None,
            public_url=os.environ.get("HARNESS_PUBLIC_URL") or None,
            discovery_model=os.environ.get("HARNESS_DISCOVERY_MODEL", "claude-sonnet-5-5"),
            desk_model=os.environ.get("HARNESS_DESK_MODEL", "claude-sonnet-5-5"),
            transport=os.environ.get("HARNESS_TRANSPORT", "https"),
            relay_url=os.environ.get("SIMHOURS_RELAY_URL", "https://simhours.10academy.org/api/mcp/relay"),
            relay_key=_secret("SIMHOURS_RELAY_KEY"),
        )
