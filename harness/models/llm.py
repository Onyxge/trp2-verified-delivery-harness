"""One model client and one tool-using agent loop.

    llm = Claude.from_env()                       # Anthropic Messages API (SIMHOURS_MODEL_ANTHROPIC_*)
    out = await run_agent(llm, model, system, task, tools, max_turns=30)

A Tool is a name, a description, a JSON schema and an async handler. The loop sends the
model the tools, runs every tool call it makes, returns the results, and stops when the
model answers without a tool call or a handler raises Finish(value).

Every call's token usage is added to `llm.usage` (per model) for the ledger.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable

import httpx

log = logging.getLogger("harness.models")

RETRY = {408, 409, 429, 500, 502, 503, 504, 529}


class Finish(Exception):
    """Raised by a tool handler to end the agent loop with a value."""

    def __init__(self, value: Any):
        self.value = value


@dataclass
class Tool:
    name: str
    description: str
    input_schema: dict[str, Any]
    handler: Callable[[dict[str, Any]], Awaitable[Any]]


@dataclass
class Claude:
    base_url: str
    api_key: str
    usage: dict[str, dict[str, int]] = field(default_factory=lambda: defaultdict(lambda: defaultdict(int)))
    max_parallel: int = 8
    fallbacks: list[str] = field(default_factory=list)   # tried in order when a model stays rate-limited or down
    guard: Any = None                                      # RunGuard: the run's budget and kill switch

    def __post_init__(self):
        self._http = httpx.AsyncClient(timeout=120)
        self._gate = asyncio.Semaphore(self.max_parallel)

    @classmethod
    def from_env(cls) -> "Claude":
        key = os.environ.get("SIMHOURS_MODEL_ANTHROPIC_API_KEY") or os.environ.get("SIMHOURS_MODEL_API_KEY")
        base = os.environ.get("SIMHOURS_MODEL_ANTHROPIC_BASE_URL") or "https://api.anthropic.com"
        if not key:
            raise SystemExit("No Anthropic key: set SIMHOURS_MODEL_ANTHROPIC_API_KEY (or SIMHOURS_MODEL_API_KEY)")
        fallbacks = [m.strip() for m in os.environ.get("HARNESS_MODEL_FALLBACKS", "").split(",") if m.strip()]
        return cls(base_url=base.rstrip("/"), api_key=key, max_parallel=int(os.environ.get("HARNESS_LLM_PARALLEL", "8")),
                   fallbacks=fallbacks)

    async def messages(self, usage: dict | None = None, **body: Any) -> dict[str, Any]:
        """One Messages API call. Retries 429/5xx and network errors; if the model stays unavailable,
        moves on to the next model in `fallbacks` (P-019). Usage is counted under the model that answered."""
        models = [body["model"]] + [m for m in self.fallbacks if m != body["model"]]
        last_error: Exception | None = None
        for n, model in enumerate(models):
            attempt_body = dict(body, model=model)
            if n:  # another model may refuse a previous model's private reasoning blocks
                attempt_body["messages"] = _without_thinking(body.get("messages", []))
                log.warning("model %s unavailable (%s); falling back to %s", models[n - 1], last_error, model)
            try:
                return await self._call(attempt_body, usage, attempts=6 if len(models) == 1 else 4)
            except _Unavailable as exc:
                last_error = exc
        raise RuntimeError(f"model unavailable after fallbacks {models}: {last_error}")

    async def _call(self, body: dict[str, Any], usage: dict | None, attempts: int) -> dict[str, Any]:
        headers = {"x-api-key": self.api_key, "anthropic-version": "2023-06-01", "content-type": "application/json"}
        delay = 2.0
        for attempt in range(attempts):
            last = attempt == attempts - 1
            if self.guard is not None:
                self.guard.before_model_call()          # raises RunStopped: budget spent or kill switch on
            try:
                async with self._gate:                  # a slot only for the request, never for the backoff
                    r = await self._http.post(f"{self.base_url}/v1/messages", headers=headers, json=body)
            except httpx.TransportError as exc:
                if last:
                    raise _Unavailable(f"network: {exc}") from exc
                log.warning("model network error %s; retry in %.0fs", exc, delay)
            else:
                if r.status_code == 200:
                    data = r.json()
                    u = data.get("usage", {})
                    tin, tout = u.get("input_tokens", 0), u.get("output_tokens", 0)
                    bucket = self.usage[body["model"]]
                    bucket["calls"] += 1
                    bucket["input_tokens"] += tin
                    bucket["output_tokens"] += tout
                    if usage is not None:   # the caller's own tally (one stage, one delivery)
                        mine = usage.setdefault(body["model"], {"calls": 0, "input_tokens": 0, "output_tokens": 0})
                        mine["calls"] += 1
                        mine["input_tokens"] += tin
                        mine["output_tokens"] += tout
                    if self.guard is not None:
                        self.guard.charge(body["model"], tin, tout)
                    return data
                if r.status_code == 404:  # the model is gone from the provider: try the next one
                    raise _Unavailable(f"HTTP 404: {r.text[:120]}")
                if r.status_code not in RETRY:
                    raise RuntimeError(f"model HTTP {r.status_code}: {r.text[:300]}")
                if last:
                    raise _Unavailable(f"HTTP {r.status_code}")
                log.warning("model %s HTTP %s; retry in %.0fs", body["model"], r.status_code, delay)
            await asyncio.sleep(delay)
            delay = min(delay * 2, 30)
        raise AssertionError("unreachable")


class _Unavailable(Exception):
    """The model stayed rate-limited, overloaded or unreachable through every retry."""


def _without_thinking(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out = []
    for m in messages:
        content = m.get("content")
        if isinstance(content, list):
            content = [b for b in content if not (isinstance(b, dict) and b.get("type") in ("thinking", "redacted_thinking"))]
        out.append({**m, "content": content})
    return out


async def run_agent(
    llm: Claude,
    model: str,
    system: str,
    task: str,
    tools: list[Tool],
    *,
    max_turns: int = 30,
    max_tokens: int = 4096,
    transcript: list[dict[str, Any]] | None = None,
    usage: dict | None = None,
) -> Any:
    """Run the loop. Returns Finish's value, or the model's last text if it stops on its own."""
    by_name = {t.name: t for t in tools}
    messages: list[dict[str, Any]] = [{"role": "user", "content": task}]
    specs = [{"name": t.name, "description": t.description, "input_schema": t.input_schema} for t in tools]
    last_text = ""
    for _ in range(max_turns):
        reply = await llm.messages(usage=usage, model=model, max_tokens=max_tokens, system=system,
                                   messages=messages, tools=specs)
        content = reply["content"]
        messages.append({"role": "assistant", "content": content})
        texts = [b["text"] for b in content if b["type"] == "text"]
        if texts:
            last_text = "\n".join(texts)
        calls = [b for b in content if b["type"] == "tool_use"]
        if transcript is not None:
            transcript.append({"assistant_text": last_text if texts else None,
                               "tool_calls": [{"name": c["name"], "input": c["input"]} for c in calls]})
        if not calls:
            return last_text
        results = []
        finish: Finish | None = None
        for call in calls:
            tool = by_name.get(call["name"])
            try:
                if tool is None:
                    raise ValueError(f"no tool named {call['name']}")
                out = await tool.handler(call["input"])
                text = out if isinstance(out, str) else json.dumps(out, default=str)
                results.append({"type": "tool_result", "tool_use_id": call["id"], "content": text[:20000]})
            except Finish as done:
                finish = done
                results.append({"type": "tool_result", "tool_use_id": call["id"], "content": "done"})
            except Exception as exc:  # the model sees the error and can recover
                results.append({"type": "tool_result", "tool_use_id": call["id"],
                                "content": f"error: {type(exc).__name__}: {exc}"[:2000], "is_error": True})
            if transcript is not None:
                transcript[-1].setdefault("results", []).append(results[-1]["content"][:2000])
        if finish is not None:
            return finish.value
        messages.append({"role": "user", "content": results})
    raise RuntimeError(f"agent did not finish in {max_turns} turns")
