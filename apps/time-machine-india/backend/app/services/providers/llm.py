"""LLM adapter (Anthropic Messages API or OpenAI Chat Completions). Returns parsed JSON."""
from __future__ import annotations

import json
import re

import httpx

from ...config import get_settings


class LLMUnavailable(RuntimeError):
    pass


class LLMError(RuntimeError):
    pass


def _extract_json(text: str) -> dict:
    text = text.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.S)
    if fence:
        text = fence.group(1)
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < 0:
        raise LLMError("model did not return JSON")
    return json.loads(text[start:end + 1])


def engine_label() -> str:
    s = get_settings()
    e = s.resolved_llm()
    return {"anthropic": f"anthropic:{s.anthropic_model}", "openai": f"openai:{s.openai_text_model}"}.get(e, "offline")


def complete_json(system: str, user: str, max_tokens: int = 4000, client: httpx.Client | None = None) -> dict:
    s = get_settings()
    engine = s.resolved_llm()
    if engine == "offline":
        raise LLMUnavailable("No LLM provider configured")
    own = client is None
    client = client or httpx.Client(timeout=180)
    try:
        if engine == "anthropic":
            r = client.post(
                "https://api.anthropic.com/v1/messages",
                headers={"x-api-key": s.anthropic_api_key, "anthropic-version": "2023-06-01", "content-type": "application/json"},
                json={"model": s.anthropic_model, "max_tokens": max_tokens, "system": system,
                      "messages": [{"role": "user", "content": user}]},
            )
            if r.status_code >= 400:
                raise LLMError(f"Anthropic API {r.status_code}: {r.text[:400]}")
            parts = r.json().get("content", [])
            return _extract_json("".join(p.get("text", "") for p in parts if p.get("type") == "text"))
        if engine == "openai":
            r = client.post(
                "https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {s.openai_api_key}"},
                json={"model": s.openai_text_model, "response_format": {"type": "json_object"},
                      "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]},
            )
            if r.status_code >= 400:
                raise LLMError(f"OpenAI API {r.status_code}: {r.text[:400]}")
            return _extract_json(r.json()["choices"][0]["message"]["content"])
        raise LLMUnavailable(f"Unknown LLM provider '{engine}'")
    finally:
        if own:
            client.close()
