"""One adapter per platform behind a single interface. To add a platform: write an adapter, add its rules, list it here."""
from __future__ import annotations

from .base import Adapter, Found, SocialError, Step
from .facebook import Facebook
from .instagram import Instagram
from .youtube import YouTube

ADAPTERS: dict[str, Adapter] = {a.platform: a for a in (Instagram(), YouTube(), Facebook())}

__all__ = ["ADAPTERS", "Adapter", "Found", "SocialError", "Step"]
