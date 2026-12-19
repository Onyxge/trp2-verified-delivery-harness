"""Configuration: every address, token, time limit and model setting comes from the environment.

Nothing here is hard-coded, so the same code runs against the mock servers, a practice world
or a live one; only the values in .env change. Tokens are never printed: use redact().
"""

from __future__ import annotations

import os
from dataclasses import dataclass

from dotenv import load_dotenv


@dataclass(frozen=True)
class Settings:
    helpdesk_url: str
    payments_url: str
    shipping_url: str
    helpdesk_token_read: str
    helpdesk_token_write: str
    payments_token_read: str
    payments_token_write: str
    shipping_token: str
    call_timeout_s: float   # the most one tool call may take
    deadline_s: float       # the most the whole job may take (the caller's deadline)
    model_base_url: str
    model_api_key: str
    model_name: str


def load() -> Settings:
    load_dotenv()
    env = os.environ
    return Settings(
        helpdesk_url=env.get("HELPDESK_URL", "http://127.0.0.1:8101/mcp"),
        payments_url=env.get("PAYMENTS_URL", "http://127.0.0.1:8102/mcp"),
        shipping_url=env.get("SHIPPING_URL", "http://127.0.0.1:8103/mcp"),
        helpdesk_token_read=env.get("HELPDESK_TOKEN_READ", ""),
        helpdesk_token_write=env.get("HELPDESK_TOKEN_WRITE", ""),
        payments_token_read=env.get("PAYMENTS_TOKEN_READ", ""),
        payments_token_write=env.get("PAYMENTS_TOKEN_WRITE", ""),
        shipping_token=env.get("SHIPPING_TOKEN", ""),
        call_timeout_s=float(env.get("CALL_TIMEOUT_S", "3")),
        deadline_s=float(env.get("DEADLINE_S", "120")),
        model_base_url=env.get("MODEL_BASE_URL", "https://openrouter.ai/api"),
        model_api_key=env.get("MODEL_API_KEY", ""),
        model_name=env.get("MODEL_NAME", "nvidia/nemotron-3-ultra-550b-a55b:free"),
    )


def redact(token: str) -> str:
    """What a token looks like in logs and on screen."""
    return "****" if token else "(missing)"
