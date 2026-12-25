"""LLM adapter (Anthropic Messages, OpenAI Chat Completions, or xAI SDK). Returns parsed JSON."""
from __future__ import annotations

import json
import re

import httpx

from ...config import get_settings
from . import xai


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
    try:
        value = json.loads(text[start:end + 1])
    except json.JSONDecodeError as exc:
        raise LLMError("model returned invalid JSON") from exc
    if not isinstance(value, dict):
        raise LLMError("model JSON response must be an object")
    return value


def engine_label() -> str:
    s = get_settings()
    e = s.resolved_llm()
    return {
        "anthropic": f"anthropic:{s.anthropic_model}",
        "openai": f"openai:{s.openai_text_model}",
        "xai": f"xai:{s.xai_chat_model}",
    }.get(e, "offline")


def _xai_complete_json(system_prompt: str, user_prompt: str, images: list[str] | None = None) -> dict:
    """Use xAI's official Python SDK; credentials stay on the backend."""
    s = get_settings()
    if not s.xai_api_key:
        raise LLMUnavailable("xAI is selected but XAI_API_KEY is not configured")
    try:
        from xai_sdk.chat import image as xai_image, system as xai_system, user as xai_user

        client = xai.client(timeout=s.xai_chat_timeout_seconds)
        chat = client.chat.create(model=s.xai_chat_model, response_format="json_object",
                                    reasoning_effort=s.xai_reasoning_effort or None)
        chat.append(xai_system(system_prompt))
        chat.append(xai_user(user_prompt, *[xai_image(i) for i in images or []]))
        response = chat.sample()
        content = getattr(response, "content", None)
        if not isinstance(content, str) or not content.strip():
            raise LLMError("xAI returned an empty response")
        return _extract_json(content)
    except LLMError:
        raise
    except Exception as exc:
        # Do not include provider response bodies or request headers: they may contain secrets.
        raise LLMError(xai.reason(exc)) from exc


def complete_json(system: str, user: str, max_tokens: int = 4000, client: httpx.Client | None = None,
                  images: list[str] | None = None) -> dict:
    """`images` are data URIs of pictures the model should look at."""
    s = get_settings()
    engine = s.resolved_llm()
    if engine == "offline":
        raise LLMUnavailable("No LLM provider configured")
    if engine == "xai":
        return _xai_complete_json(system, user, images)
    own = client is None
    client = client or httpx.Client(timeout=180)
    try:
        if engine == "anthropic":
            seen = [{"type": "image", "source": {"type": "base64", "media_type": i[5:].split(";", 1)[0], "data": i.split(",", 1)[1]}} for i in images or []]
            r = client.post(
                "https://api.anthropic.com/v1/messages",
                headers={"x-api-key": s.anthropic_api_key, "anthropic-version": "2023-06-01", "content-type": "application/json"},
                json={"model": s.anthropic_model, "max_tokens": max_tokens, "system": system,
                      "messages": [{"role": "user", "content": [*seen, {"type": "text", "text": user}] if seen else user}]},
            )
            if r.status_code >= 400:
                raise LLMError(f"Anthropic API {r.status_code}: provider rejected the request")
            parts = r.json().get("content", [])
            return _extract_json("".join(p.get("text", "") for p in parts if p.get("type") == "text"))
        if engine == "openai":
            r = client.post(
                "https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {s.openai_api_key}"},
                json={"model": s.openai_text_model, "response_format": {"type": "json_object"},
                      "messages": [{"role": "system", "content": system}, {"role": "user", "content": [{"type": "text", "text": user}, *[{"type": "image_url", "image_url": {"url": i}} for i in images]] if images else user}]},
            )
            if r.status_code >= 400:
                raise LLMError(f"OpenAI API {r.status_code}: provider rejected the request")
            return _extract_json(r.json()["choices"][0]["message"]["content"])
        raise LLMUnavailable(f"Unknown LLM provider '{engine}'")
    finally:
        if own:
            client.close()
