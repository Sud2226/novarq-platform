"""AI calls for trends, through the studio's existing provider setting, with a daily limit."""
from __future__ import annotations

import time

from ..config import get_settings
from ..db import session_scope
from ..services.providers import llm
from .util import log, units_today
from ..studio import usage


class AIUnavailable(RuntimeError):
    pass


def available() -> bool:
    return llm.engine_label() != "offline"


def ask(action: str, system: str, user: str, max_tokens: int = 6000) -> dict:
    if not available():
        raise AIUnavailable("This needs an AI provider. Add an xAI, Anthropic or OpenAI key (see Settings).")
    limit = get_settings().trends_ai_calls_per_day
    with session_scope() as db:
        used = units_today(db, "ai")
    if used >= limit:
        raise AIUnavailable(f"Today's limit of {limit} AI calls for trends is used up (TRENDS_AI_CALLS_PER_DAY).")
    t0 = time.monotonic()
    try:
        data = usage.text(system, user, area="trends", max_tokens=max_tokens)
    except (llm.LLMError, llm.LLMUnavailable) as e:
        log("ai", action, "error", units=1, message=str(e), ms=int(1000 * (time.monotonic() - t0)))
        raise AIUnavailable(str(e)) from e
    log("ai", action, "ok", units=1, ms=int(1000 * (time.monotonic() - t0)))
    return data
