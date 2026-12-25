"""What each platform accepts through its official API, checked December 2026. Data only; edit here when a platform changes."""
from __future__ import annotations

from dataclasses import dataclass, field

LABELS = {"instagram": "Instagram", "youtube": "YouTube", "facebook": "Facebook"}
PLANNED = {  # shown as not available; an adapter in app/social/adapters makes one live
    "linkedin": "Needs LinkedIn's Community Management API approval", "x": "Needs a paid X API plan", "pinterest": "Needs a Pinterest developer app with Standard access",
}
FORMATS = {"reel": "Reel", "video": "Video", "image": "Image post", "carousel": "Carousel", "story": "Story"}
YOUTUBE_CATEGORIES = {"1": "Film & Animation", "2": "Autos & Vehicles", "10": "Music", "15": "Pets & Animals", "17": "Sports", "19": "Travel & Events", "20": "Gaming", "22": "People & Blogs", "23": "Comedy", "24": "Entertainment",
                      "25": "News & Politics", "26": "Howto & Style", "27": "Education", "28": "Science & Technology", "29": "Nonprofits & Activism"}


@dataclass(frozen=True)
class Rule:
    kinds: tuple[str, ...]  # video|image|carousel
    seconds: tuple[float, float] | None = None
    ratio: tuple[float, float] | None = None  # width / height; outside it the platform refuses or crops
    best: str = "9:16"
    max_mb: int | None = None
    items: tuple[int, int] | None = None
    note: str = ""
    warn_ratio: tuple[float, float] | None = None
    aspects: tuple[str, ...] = field(default=())


RULES: dict[str, dict[str, Rule]] = {
    "instagram": {
        "reel": Rule(("video",), (3, 900), (0.01, 10), "9:16", 300, warn_ratio=(0.5, 0.65), aspects=("9:16",)),
        "image": Rule(("image",), None, (0.75, 1.91), "4:5", 8, aspects=("4:5", "1:1")),
        "carousel": Rule(("carousel",), None, (0.75, 1.91), "4:5", 8, (2, 10), "Instagram crops every picture to the shape of the first one.", aspects=("4:5", "1:1")),
        "story": Rule(("video", "image"), (3, 60), (0.1, 10), "9:16", 100, note="Meta may refuse Stories for some creator accounts. The caption isn't shown on a Story.", warn_ratio=(0.5, 0.65), aspects=("9:16",)),
    },
    "youtube": {
        "video": Rule(("video",), (1, 43200), None, "16:9", 256_000, note="YouTube decides what is a Short: vertical or square, up to 3 minutes. There is no separate Shorts upload.", aspects=("16:9", "9:16")),
    },
    "facebook": {
        "reel": Rule(("video",), (3, 90), (0.55, 0.58), "9:16", 1000, note="Facebook picks the cover of a Reel posted through its API.", aspects=("9:16",)),
        "video": Rule(("video",), (1, 14400), None, "16:9", 10_000, aspects=("16:9", "1:1", "4:5", "9:16")),
        "image": Rule(("image",), None, None, "4:5", 10, aspects=("4:5", "1:1", "16:9")),
        "carousel": Rule(("carousel",), None, None, "4:5", 10, (2, 10), "Posted as an album of photos.", aspects=("4:5", "1:1")),
        "story": Rule(("video", "image"), (3, 60), (0.5, 0.65), "9:16", 1000, note="The caption isn't shown on a Story.", aspects=("9:16",)),
    },
}
LIMITS = {"instagram": {"caption": 2200, "hashtags": 30}, "youtube": {"title": 100, "description": 5000, "tags": 500}, "facebook": {"caption": 63206, "title": 255}}
DAY_CAP = {("facebook", "reel"): 30, ("youtube", "video"): 100}  # through the API in 24 hours


def formats_for(platform: str, kind: str) -> list[str]:
    return [f for f, r in RULES[platform].items() if kind in r.kinds]


def pick_format(platform: str, kind: str, seconds: float | None, ratio: float | None) -> str | None:
    """The best format for this content, or None when the platform has none."""
    options = formats_for(platform, kind)
    if not options:
        return None
    if platform == "facebook" and kind == "video":
        return "reel" if (seconds or 0) <= 90 and ratio and 0.55 <= ratio <= 0.58 else "video"
    return options[0]


def public() -> dict:
    return {"labels": LABELS, "planned": PLANNED, "formats": FORMATS, "categories": YOUTUBE_CATEGORIES, "limits": LIMITS,
            "rules": {p: {f: {"kinds": r.kinds, "seconds": r.seconds, "best": r.best, "note": r.note, "aspects": r.aspects} for f, r in v.items()} for p, v in RULES.items()}}
