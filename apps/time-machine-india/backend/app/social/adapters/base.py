from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable

import httpx
from sqlalchemy.orm import Session

from ..models import SocialAccount
from ..platforms import LIMITS, RULES


class SocialError(RuntimeError):
    """kind: retry (temporary) | permanent | reauth (sign in again) | unclear (may already be posted; a person must look)."""

    def __init__(self, message: str, kind: str = "permanent", wait: int | None = None):
        super().__init__(message)
        self.kind, self.wait = kind, wait  # seconds until the next try


@dataclass
class Found:
    """An account the person allowed."""
    external_id: str
    name: str
    token: str
    handle: str = ""
    account_type: str = ""
    avatar_url: str = ""
    url: str = ""
    refresh: str = ""
    expires_at: datetime | None = None
    scopes: list[str] = field(default_factory=list)
    can_publish: bool = True
    problem: str = ""
    stats: dict = field(default_factory=dict)


@dataclass
class Media:
    path: Path
    kind: str  # video|image
    width: int
    height: int
    seconds: float | None
    size: int
    public_url: Callable[[], str]


@dataclass
class Post:
    """What an adapter gets for one step. save() stores progress at once, before anything that can't be undone."""
    format: str
    fields: dict
    media: list[Media]
    cover: Media | None
    ai_generated: bool
    state: dict
    save: Callable[[int | None], None]
    account: SocialAccount
    token: str
    external_id: str = ""


@dataclass
class Step:
    """status: processing (look again after `wait` seconds) or published."""
    status: str
    wait: int = 30
    external_id: str = ""
    permalink: str = ""
    note: str = ""


def http_client() -> httpx.Client:  # patched in tests
    return httpx.Client(timeout=httpx.Timeout(90, connect=15))


class Adapter:
    platform = ""
    scopes: list[str] = []

    # --- connecting
    def ready(self, db: Session) -> str:
        """Empty when people can connect; otherwise what is missing."""
        raise NotImplementedError

    def authorize_url(self, db: Session, state: str, verifier: str, redirect_uri: str) -> str:
        raise NotImplementedError

    def connect(self, db: Session, code: str, verifier: str, redirect_uri: str) -> list[Found]:
        raise NotImplementedError

    def token(self, db: Session, a: SocialAccount) -> str:
        """A working access token, renewed when needed."""
        raise NotImplementedError

    def profile(self, db: Session, a: SocialAccount, token: str) -> None:
        raise NotImplementedError

    def disconnect(self, db: Session, a: SocialAccount) -> str:
        """Forget access. Returns a sentence for the person, or nothing."""
        a.token_enc = a.refresh_enc = ""
        return ""

    # --- publishing
    def step(self, post: Post) -> Step:
        raise NotImplementedError

    # --- numbers. None = the platform doesn't give this one; it is never shown as zero
    def post_stats(self, a: SocialAccount, token: str, external_id: str, fmt: str, state: dict) -> dict:
        raise NotImplementedError

    def account_stats(self, a: SocialAccount, token: str) -> dict:
        raise NotImplementedError

    # --- checks before publishing
    def check(self, fmt: str, media: list[Media], f: dict) -> tuple[list[str], list[str]]:
        rule, errors, warnings = RULES[self.platform][fmt], [], []
        if rule.items and not rule.items[0] <= len(media) <= rule.items[1]:
            errors.append(f"Needs {rule.items[0]} to {rule.items[1]} pictures; this has {len(media)}")
        for i, m in enumerate(media, 1):
            which = f"Picture {i}: " if len(media) > 1 else ""
            if m.kind == "video" and rule.seconds and m.seconds is not None and not rule.seconds[0] - 0.05 <= m.seconds <= rule.seconds[1] + 0.5:
                errors.append(f"Must be {rule.seconds[0]:g} to {rule.seconds[1]:g} seconds long; this is {m.seconds:.0f}")
            if rule.max_mb and m.size > rule.max_mb * 1_000_000:
                errors.append(f"{which}The file is {m.size / 1e6:.0f} MB; the limit is {rule.max_mb} MB")
            ratio = m.width / m.height if m.height else 1
            if rule.ratio and not rule.ratio[0] - 0.005 <= ratio <= rule.ratio[1] + 0.005:
                errors.append(f"{which}The shape {m.width} x {m.height} isn't accepted. Make a {rule.best} version")
            elif rule.warn_ratio and not rule.warn_ratio[0] <= ratio <= rule.warn_ratio[1]:
                warnings.append(f"{which}Looks best at {rule.best}; this is {m.width} x {m.height} and will show empty space or be cropped")
        lim, tags = LIMITS[self.platform], f.get("hashtags") or []
        if "caption" in lim and fmt != "story" and len(caption_of(f)) > lim["caption"]:
            errors.append(f"The text with hashtags has {len(caption_of(f)):,} characters; the limit is {lim['caption']:,}")
        if len(tags) > lim.get("hashtags", 999):
            errors.append(f"At most {lim['hashtags']} hashtags")
        return errors, warnings


def caption_of(f: dict) -> str:
    return "\n\n".join(x for x in [(f.get("caption") or "").strip(), " ".join(f.get("hashtags") or [])] if x)
