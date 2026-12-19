"""The model client falls back to the next model when one stays rate-limited (P-019)."""

from __future__ import annotations

import json

import httpx

from harness.models import llm as llm_module
from harness.models.llm import Claude


async def test_rate_limited_model_falls_back_and_usage_names_who_answered(monkeypatch):
    async def no_wait(_seconds):
        return None
    monkeypatch.setattr(llm_module.asyncio, "sleep", no_wait)
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        seen.append((body["model"], [b.get("type") for m in body["messages"] if isinstance(m["content"], list) for b in m["content"]]))
        if body["model"] == "busy/model:free":
            return httpx.Response(429, json={"error": {"type": "rate_limit_error"}})
        return httpx.Response(200, json={"content": [{"type": "text", "text": "OK"}],
                                         "usage": {"input_tokens": 7, "output_tokens": 1}})

    llm = Claude(base_url="https://example.test", api_key="k", fallbacks=["busy/model:free", "spare/model:free"])
    llm._http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    usage = {}
    history = [{"role": "user", "content": "hi"},
               {"role": "assistant", "content": [{"type": "thinking", "thinking": "", "signature": ""}, {"type": "text", "text": "x"}]},
               {"role": "user", "content": "again"}]
    out = await llm.messages(usage=usage, model="busy/model:free", max_tokens=10, messages=history)
    assert out["content"][0]["text"] == "OK"
    assert list(usage) == ["spare/model:free"]                       # counted under the model that answered
    assert [m for m, _ in seen].count("busy/model:free") == 4        # retried, then gave up on it
    assert "thinking" not in seen[-1][1]                             # reasoning blocks dropped on fallback
