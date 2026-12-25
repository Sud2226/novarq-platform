"""Data sources. Each uses an official API or a feed its publisher offers; none scrapes pages or signs in as a person."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime


class SourceError(RuntimeError):
    """Readable reason a source could not be used."""


@dataclass
class Signal:
    title: str
    source: str
    external_id: str
    kind: str = "search"
    geo: str = "IN"
    url: str = ""
    evidence_title: str = ""
    publisher: str = ""
    context: str = ""
    category: str = ""  # only when the source already knows it
    era: str = ""
    nostalgia: bool | None = None
    metrics: list[tuple[str, float, datetime]] = field(default_factory=list)
    data: dict = field(default_factory=dict)
    more_sources: list[dict] = field(default_factory=list)  # [{url,title,publisher}]


@dataclass(frozen=True)
class SourceInfo:
    key: str
    name: str
    every_minutes: int
    provides: str
    needs: str = ""  # environment variables or access
    limits: str = ""


def registry() -> dict:
    from . import google_trends, instagram, onthisday, reddit, wikipedia, x, youtube

    return {m.INFO.key: m for m in (google_trends, wikipedia, onthisday, youtube, instagram, x, reddit)}
