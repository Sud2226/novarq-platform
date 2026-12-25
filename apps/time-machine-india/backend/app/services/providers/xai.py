"""Shared xAI (Grok) client and plain-language error reasons. The key never leaves the backend."""
from __future__ import annotations

from ...config import get_settings

# Problems with the account itself: every further call would fail the same way.
_ACCOUNT = {
    "UNAUTHENTICATED": "xAI rejected the API key (check XAI_API_KEY)",
    "PERMISSION_DENIED": "xAI refused access: usually no API credit on the team, or the key is not allowed to use this model",
    "RESOURCE_EXHAUSTED": "xAI credit, spending limit or rate limit reached",
}
_OTHER = {
    "NOT_FOUND": "xAI does not offer this model to the account",
    "INVALID_ARGUMENT": "xAI rejected the request (wrong key format, setting or content)",
    "DEADLINE_EXCEEDED": "xAI took too long to answer",
    "UNAVAILABLE": "xAI is temporarily unavailable",
}


def client(timeout: int = 180):
    s = get_settings()
    if not s.xai_api_key:
        raise RuntimeError("XAI_API_KEY is not configured")
    from xai_sdk import Client

    return Client(api_key=s.xai_api_key, timeout=timeout)


def _code(exc: Exception) -> str:
    """gRPC status name, or the code of an xAI media-generation error."""
    code = getattr(exc, "code", None)
    if callable(code):
        code = code()
    return str(getattr(code, "name", code) or "").upper()


def is_account_error(exc: Exception) -> bool:
    return _code(exc) in _ACCOUNT


def reason(exc: Exception) -> str:
    """Fixed wording only: provider messages can echo request content."""
    code = _code(exc)
    return _ACCOUNT.get(code) or _OTHER.get(code) or f"xAI request failed ({code or type(exc).__name__})"


def cost(response) -> float | None:
    """What xAI says the request cost in USD, when it says."""
    value = getattr(response, "cost_usd", None)
    return float(value) if isinstance(value, (int, float)) else None
