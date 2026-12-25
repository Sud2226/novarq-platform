"""Redact secrets from every log line (API, uvicorn access log, Celery, httpx).

httpx logs full request URLs at INFO, and Instagram GET calls carry `access_token=` in the query
string; uvicorn's access log records the OAuth callback's `code=` and `state=`. Both would land in
`docker compose logs` without this filter.
"""
from __future__ import annotations

import logging
import re

_PATTERNS = [
    (re.compile(r"(?i)\b(access_token|refresh_token|id_token|input_token|fb_exchange_token|client_secret|app_secret|code|state|token|password|secret)=([^&\s\"']+)"), r"\1=[REDACTED]"),
    (re.compile(r'(?i)("(?:access_token|refresh_token|id_token|client_secret|app_secret|token|password|secret)"\s*:\s*")[^"]*(")'), r"\1[REDACTED]\2"),
    (re.compile(r"(?i)\b(bearer)\s+[A-Za-z0-9._~+/=-]{8,}"), r"\1 [REDACTED]"),
    (re.compile(r"\bIG[A-Za-z0-9_-]{20,}"), "[REDACTED_IG_TOKEN]"),
    (re.compile(r"\bEAA[A-Za-z0-9]{20,}"), "[REDACTED_FB_TOKEN]"),
]
_literals: set[str] = set()


def register_secret(value: str | None) -> None:
    """Redact this exact value wherever it appears (app secret, studio token, ...)."""
    if value and len(value) >= 8:
        _literals.add(value)


def redact(text: str) -> str:
    for lit in sorted(_literals, key=len, reverse=True):
        if lit in text:
            text = text.replace(lit, "[REDACTED]")
    for pat, rep in _PATTERNS:
        text = pat.sub(rep, text)
    return text


def _clean(v):
    return redact(v) if isinstance(v, str) else v


class RedactFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = redact(record.msg)
        if isinstance(record.args, tuple):
            record.args = tuple(_clean(a) for a in record.args)  # keep the tuple: uvicorn's formatter unpacks it
        elif isinstance(record.args, dict):
            record.args = {k: _clean(v) for k, v in record.args.items()}
        if record.exc_text:
            record.exc_text = redact(record.exc_text)
        return True


_FILTER = RedactFilter()


def install() -> None:
    from .config import get_settings

    s = get_settings()
    for v in (s.app_secret_key, s.app_secret_key_previous, s.studio_api_token, s.instagram_app_secret,
              s.anthropic_api_key, s.openai_api_key, s.xai_api_key, s.elevenlabs_api_key, s.youtube_api_key, s.youtube_client_secret, s.x_bearer_token, s.reddit_client_secret, s.s3_secret_access_key):
        register_secret(v)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    names = ["", "uvicorn", "uvicorn.access", "uvicorn.error", "celery", "celery.task", "celery.worker", "httpx"]
    for name in names:
        lg = logging.getLogger(name)
        if _FILTER not in lg.filters:
            lg.addFilter(_FILTER)
        for h in lg.handlers:
            if _FILTER not in h.filters:
                h.addFilter(_FILTER)
